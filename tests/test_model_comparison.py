"""Model comparisons use only configured site profiles. No network or inference."""

import json
from unittest import TestCase
from unittest.mock import patch
from analyzer import semantic
from verification.national.site_compare import profile


class ModelComparisonTests(TestCase):
    def test_profiles_and_wire_options(self):
        for port, name in [("8015", "deepseek-v41"), ("8016", "Qwen4-35B-A3B")]:
            model = profile(port)
            self.assertEqual(model["model"], name)
            model.setdefault("request_options", {})["model"] = "unexpected"
            with patch.object(semantic, "HTTPConnection") as client:
                response = client.return_value.getresponse.return_value
                response.status = 200
                response.read.return_value = (
                    b'{"choices":[{"finish_reason":"stop","message":{"content":"{}"}}]}'
                )
                semantic.complete(
                    model,
                    {},
                    system_prompt="synthetic",
                    response_format={"type": "json_object"},
                )
                body = json.loads(client.return_value.request.call_args.args[2])
                self.assertEqual(body["model"], name)
                self.assertEqual(
                    body.get("chat_template_kwargs"),
                    {"reasoning_effort": "off"} if port == "8016" else None,
                )
                self.assertEqual(body["temperature"], 0)
                self.assertEqual(body["max_tokens"], 10000)

    def test_unknown_endpoint(self):
        with self.assertRaises(KeyError):
            profile("other")
