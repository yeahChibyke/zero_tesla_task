import io
import json
import unittest
from unittest.mock import patch

from openrouter_client import classify, enforce
from urgency import Urgency


class TestOpenRouter(unittest.TestCase):
    def test_rules(self):
        for code, text, predicted, expected in [
            ("ABS_w002", "App login", "routine", "safety_urgent"),
            ("NONE", "Soft pedal", "soon", "safety_urgent"),
            ("NONE", "Vehicle veers", "safety_urgent", "safety_urgent"),
            ("UI_a004", "Screen flickers", "safety_urgent", "soon"),
        ]:
            msg = Urgency(vehicle_alert_code=code, message_text=text)
            self.assertEqual(enforce(msg, predicted), expected)

    @patch("openrouter_client.urlopen")
    def test_response(self, send):
        msg = Urgency(vehicle_alert_code="NONE", message_text="Account")
        for content in ['{"1":"soon","0":"routine"}', '{"0":"soon"}', '{"0":"bad","1":"soon"}']:
            data = {"model": "example", "choices": [{"message": {"content": content}}]}
            send.return_value = io.BytesIO(json.dumps(data).encode())
            if "routine" in content:
                self.assertEqual(classify([msg, msg], "dummy"), ("example", ["routine", "soon"]))
                body = json.loads(send.call_args.args[0].data)
                self.assertEqual(body["model"], "openrouter/free")
                sent = json.loads(body["messages"][1]["content"])
                self.assertEqual(set(sent["0"]), set(Urgency.model_fields))
            else:
                with self.assertRaises(ValueError):
                    classify([msg, msg], "dummy")
