// 构建后把 public/models 复制到 dist/models。
// vite.config.js 因本机安全策略设了 copyPublicDir: false，
// 导致生产模式下 /models/body_render.png 404（人体图空白），此处补上。
import { cpSync, existsSync, mkdirSync } from 'node:fs'
import { resolve, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const src = resolve(root, 'public/models')
const dst = resolve(root, 'dist/models')
if (existsSync(src)) {
  mkdirSync(dst, { recursive: true })
  cpSync(src, dst, { recursive: true })
  console.log('[copy-models] public/models → dist/models 完成')
} else {
  console.warn('[copy-models] 未找到 public/models，跳过')
}
