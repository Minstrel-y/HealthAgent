#!/usr/bin/env python3
"""首位超级管理员初始化 / 存量账号提权（冷启动引导）。

对外注册已彻底关闭，账号一律由 super_admin 后台开通；本脚本是唯一的
「系统外」入口：创建首位 super_admin，或把已有账号提升为 super_admin。

示例：
    python bootstrap_admin.py --username admin                       # 创建首位 super_admin（交互式密码）
    python bootstrap_admin.py --username admin --promote             # 把已有 admin 提升为 super_admin
    python bootstrap_admin.py --username admin --role doctor         # 创建医生（旧用法保留）

只依赖标准库 + db/config，无需 fastapi，可在 pip install 之前运行。
"""
import argparse
import getpass
import sys

import db

ROLE_VALUES = ("user", "doctor", "admin", "super_admin")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="创建首位超级管理员 / 提升已有账号（冷启动引导）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "示例：\n"
            "  python bootstrap_admin.py --username admin\n"
            "  python bootstrap_admin.py --username admin --promote\n"
            "  python bootstrap_admin.py --username doctor1 --role doctor\n"
        ),
    )
    parser.add_argument("--username", required=True, help="登录账号")
    parser.add_argument("--password", help="密码（>=8 位）；不传则交互式输入")
    parser.add_argument("--role", choices=ROLE_VALUES, default="super_admin",
                        help="创建时的角色，默认 super_admin")
    parser.add_argument("--promote", action="store_true",
                        help="把已有账号提升为 super_admin（不覆盖密码）")
    args = parser.parse_args(argv)

    username = (args.username or "").strip()
    if not username:
        parser.error("用户名不能为空")

    # 首次运行 health.db 还没有表结构，先初始化。
    db.init_db()
    existing = db.get_user_row(username)

    if args.promote:
        if not existing:
            print(f"[失败] 账号 {username!r} 不存在，无法提升", file=sys.stderr)
            return 1
        if not db.set_role(username, "super_admin"):
            print("[失败] 提升失败", file=sys.stderr)
            return 1
        db.bump_token_version(username)
        db.audit_events("system", "bootstrap.promote_super_admin", username)
        print(f"[成功] 已将 {username} 提升为 super_admin（其旧 token 已作废）")
        return 0

    if existing:
        print(f"[失败] 账号 {username!r} 已存在。如需提升为 super_admin 请加 --promote。",
              file=sys.stderr)
        return 1

    password = args.password or getpass.getpass("密码（至少 8 位）: ")
    if len(password) < 8:
        parser.error("密码至少 8 位")

    # 首位 super_admin 是自己设定的密码，无需强制改密；后台开通的账号才强制改密。
    must_change = args.role != "super_admin"
    if not db.create_user(username, password, role=args.role, must_change_password=must_change):
        print("[失败] 创建账号失败", file=sys.stderr)
        return 1

    db.audit_events("system", "bootstrap.create_privileged", username)
    print(f"[成功] 已创建 {args.role} 账号：{username}")
    print("super_admin 登录后进入 /super_admin/dashboard 开通其他账号。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
