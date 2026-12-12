"""Test brain.py's tool loop with a fake Claude client (no API calls, no cost)."""

import os
import sys
import types
import unittest
from types import SimpleNamespace as NS

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

if "anthropic" not in sys.modules:
    try:
        import anthropic  # noqa: F401
    except ModuleNotFoundError:  # stub just enough of the SDK for brain.py to import
        stub = types.ModuleType("anthropic")
        for name in ["AuthenticationError", "RateLimitError", "APIStatusError", "APIConnectionError"]:
            setattr(stub, name, type(name, (Exception,), {}))
        stub.Anthropic = object
        sys.modules["anthropic"] = stub

import brain  # noqa: E402


def text(t):
    return NS(type="text", text=t)


def tool_use(id_, name, input_):
    return NS(type="tool_use", id=id_, name=name, input=input_)


class FakeClient:
    """Replays scripted responses and records each request's messages."""

    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []
        self.beta = NS(messages=NS(create=self.create))

    def create(self, **kwargs):
        self.requests.append([dict(m) for m in kwargs["messages"]])
        self.tools = kwargs["tools"]
        return self.responses.pop(0)


class TestBrainLoop(unittest.TestCase):
    def setUp(self):
        brain.reset()

    def use(self, *responses):
        brain._client = FakeClient(responses)
        return brain._client

    def test_plain_answer(self):
        self.use(NS(stop_reason="end_turn", content=[text("Hello Warda!")]))
        self.assertEqual(brain.ask("hi"), "Hello Warda!")
        self.assertEqual([m["role"] for m in brain._history], ["user", "assistant"])

    def test_tool_call_then_answer(self):
        client = self.use(
            NS(stop_reason="tool_use", content=[tool_use("t1", "flip_coin", {}),
                                                tool_use("t2", "get_time_and_date", {})]),
            NS(stop_reason="end_turn", content=[text("Heads, and it's morning.")]),
        )
        seen = []
        reply = brain.ask("flip a coin and tell me the time", on_tool=lambda n, a: seen.append(n))
        self.assertEqual(reply, "Heads, and it's morning.")
        self.assertEqual(seen, ["flip_coin", "get_time_and_date"])
        # both results go back together, in one user message, matching the ids
        results = client.requests[1][-1]["content"]
        self.assertEqual([r["tool_use_id"] for r in results], ["t1", "t2"])
        self.assertTrue(results[0]["content"].startswith("It's "))
        self.assertEqual([m["role"] for m in brain._history], ["user", "assistant", "user", "assistant"])
        tool_names = {t["name"] for t in client.tools}
        self.assertIn("weather", tool_names)

    def test_risky_tool_is_cancelled_without_confirmation(self):
        client = self.use(
            NS(stop_reason="tool_use", content=[tool_use("t1", "power_action", {"action": "shutdown"})]),
            NS(stop_reason="end_turn", content=[text("Okay, I won't.")]),
        )
        brain.ask("shut down")
        self.assertEqual(client.requests[1][-1]["content"][0]["content"], "Okay, I've cancelled that.")

    def test_error_before_answer_drops_prompt(self):
        class Offline(brain.anthropic.APIConnectionError):
            def __init__(self):  # skip the SDK's constructor arguments
                Exception.__init__(self, "offline")

        def fail(**kwargs):
            raise Offline()

        brain._client = NS(beta=NS(messages=NS(create=fail)))
        self.assertIn("can't connect", brain.ask("hello"))
        self.assertEqual(brain._history, [])

    def test_runaway_loop_stops(self):
        looping = NS(stop_reason="tool_use", content=[tool_use("t", "flip_coin", {})])
        self.use(*[looping] * brain.MAX_TOOL_ROUNDS)
        self.assertIn("more steps", brain.ask("keep flipping"))
        self.assertEqual(brain._history[-1]["role"], "user")  # every tool call got a result


if __name__ == "__main__":
    unittest.main()
