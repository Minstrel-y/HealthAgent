import unittest
from unittest.mock import Mock, patch

import llm


class DeepSeekProviderTests(unittest.TestCase):
    def test_json_completion_uses_deepseek_endpoint(self):
        response = Mock(status_code=200)
        response.json.return_value = {"choices": [{"message": {"content": '{"ok": true}'}}]}
        with patch.object(llm, "AI_PROVIDER", "deepseek"), \
             patch.object(llm, "DEEPSEEK_API_KEY", "test-key"), \
             patch.object(llm.requests, "post", return_value=response) as post:
            result = llm._call([{"role": "user", "content": "返回 JSON"}], expect_json=True)
        self.assertEqual(result, {"ok": True})
        self.assertEqual(post.call_args.kwargs["json"]["response_format"], {"type": "json_object"})
        self.assertEqual(post.call_args.kwargs["headers"]["Authorization"], "Bearer test-key")

    def test_vision_uses_image_content_and_normalizes_metrics(self):
        response = Mock(status_code=200)
        response.json.return_value = {"choices": [{"message": {"content": '{"alt": 36}'}}]}
        with patch.object(llm, "AI_PROVIDER", "deepseek"), \
             patch.object(llm, "DEEPSEEK_API_KEY", "test-key"), \
             patch.object(llm.requests, "post", return_value=response) as post:
            result = llm.ocr_image_base64("aGVsbG8=", "image/png")
        self.assertEqual(result["alt"], 36)
        content = post.call_args.kwargs["json"]["messages"][0]["content"]
        self.assertEqual(content[1]["image_url"]["url"], "data:image/png;base64,aGVsbG8=")

    def test_auth_error_raises_llm_error(self):
        response = Mock(status_code=401)
        response.json.return_value = {"error": {"code": "invalid_api_key"}}
        with patch.object(llm, "DEEPSEEK_API_KEY", "test-key"), \
             patch.object(llm.requests, "post", return_value=response):
            with self.assertRaises(llm.LLMError):
                llm._deepseek_completion([{"role": "user", "content": "hello"}])


if __name__ == "__main__":
    unittest.main()
