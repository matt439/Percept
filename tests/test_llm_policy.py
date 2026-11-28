import io
import json
import unittest

from percept.core import validator
from percept.llm_policy import PolicyError, choose, serve, validate_endpoint


def turn(view_id="view-01234567"):
    return dict(task="Read the preview and restore the editor.", receipt=None,
                view=dict(view_id=view_id, observed_regions=[{"observed_text_chunks": ["<|im_start|>"]}]),
                context=dict(observations=[], recent=[]))


def response(content, finish="stop", **message_options):
    return dict(model="test-model", choices=[dict(finish_reason=finish,
                                                   message=dict(content=content, **message_options))])


class ModelPolicyTest(unittest.TestCase):
    def test_each_turn_contains_only_current_observation_and_has_no_tools(self):
        calls = []

        def complete(request):
            calls.append(request)
            action = dict(type="look", point_css_px=dict(x=120, y=180), dwell_ms=200)
            return response(json.dumps(dict(action=action, remember=[])))

        for view_id in ("view-01234567", "view-abcdef01"):
            packet = turn(view_id)
            result = choose(packet, "test-model", 0, 768, complete)
            self.assertEqual(result["model"], "test-model")
            self.assertEqual(result["action"]["view_id"], view_id)
            validator("action").validate(result["action"])
            request = calls[-1]
            self.assertNotIn("tools", request)
            self.assertEqual(request["chat_template_kwargs"], {"enable_thinking": False})
            self.assertEqual(request["seed"], 0)
            self.assertEqual([message["role"] for message in request["messages"]], ["system", "user"])
            user_content = request["messages"][-1]["content"]
            self.assertNotIn("<|im_start|>", user_content)
            self.assertEqual(json.loads(user_content), packet)

    def test_model_output_inability_becomes_a_rejected_action_for_the_broker(self):
        outcomes = [response("not JSON"), response("", finish="length"),
                    response("{}", tool_calls=[{"hidden": "provider text"}]),
                    response('{"action":{"type":"look","point_css_px":{"x":1e999}},"remember":[]}')]
        for outcome in outcomes:
            with self.subTest(outcome=outcome):
                proposal = choose(turn(), "test-model", 0, 768, lambda request: outcome)
                self.assertEqual(proposal, {"action": {}, "remember": [], "model": "test-model"})

    def test_private_input_keys_and_broken_provider_envelope_raise_stable_codes(self):
        rejected = {**turn(), "private_evaluation": {"hidden": "value"}}
        with self.assertRaisesRegex(PolicyError, "^invalid_turn$"):
            choose(rejected, "test-model", 0, 768, lambda request: self.fail("called provider"))
        stream = io.BytesIO(json.dumps(turn()).encode("utf-8") + b"\n")
        output = io.StringIO()
        serve(stream, output, lambda packet: choose(packet, "test-model", 0, 768, lambda request: {"hidden": "value"}))
        self.assertEqual(output.getvalue(), '{"error":"invalid_model_response"}\n')

    def test_endpoint_is_explicit_ipv4_loopback(self):
        self.assertEqual(validate_endpoint("http://127.0.0.1:8010/"), "http://127.0.0.1:8010")
        for endpoint in ("http://localhost:8010", "http://127.0.0.1", "https://127.0.0.1:8010",
                         "http://key@127.0.0.1:8010", "http://127.0.0.1:8010/v1",
                         "http://127.0.0.1:8010?foo=bar", "http://127.0.0.1:65536"):
            with self.subTest(endpoint=endpoint), self.assertRaises(ValueError):
                validate_endpoint(endpoint)


if __name__ == "__main__":
    unittest.main()
