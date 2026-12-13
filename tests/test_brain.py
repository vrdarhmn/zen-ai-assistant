"""Test brain.py's tool loop with a fake Gemini (no internet, no quota used)."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import brain  # noqa: E402


def text(t):
    return {"text": t}


def call(name, args, id_=None):
    fc = {"name": name, "args": args}
    if id_:
        fc["id"] = id_
    return {"functionCall": fc}


def turn(*parts):
    return [{"candidates": [{"content": {"role": "model", "parts": list(parts)}, "finishReason": "STOP"}]}]


class TestBrainLoop(unittest.TestCase):
    def setUp(self):
        brain.reset()
        self.saved = (brain._request, dict(brain._state), os.environ.get("GEMINI_API_KEY"))
        os.environ["GEMINI_API_KEY"] = "test-key-not-real"
        brain._state.update(model="gemini-test", backups=[], think={}, cool={}, mode="online")
        self.requests = []

    def tearDown(self):
        brain._request, state, key = self.saved
        brain._state.clear()
        brain._state.update(state)
        if key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = key
        brain.reset()

    def use(self, *responses):
        queue = list(responses)

        def fake(url, body=None, stream=False):
            self.requests.append([dict(m) for m in body["contents"]])
            reply = queue.pop(0)
            if isinstance(reply, Exception):
                raise reply
            yield from reply
        brain._request = fake

    def test_plain_answer_streams(self):
        self.use(turn(text("Hello Warda!")))
        chunks = []
        self.assertEqual(brain.ask("hi", on_text=chunks.append), "Hello Warda!")
        self.assertEqual(chunks, ["Hello Warda!"])
        self.assertEqual([m["role"] for m in brain._history], ["user", "model"])

    def test_independent_tools_run_together(self):
        import threading
        import time
        import skills
        started = []

        def slow(**kw):
            started.append(time.perf_counter())
            time.sleep(0.3)
            return threading.current_thread().name

        skills.SKILLS["zz_slow"] = skills.Skill("zz_slow", slow, "test")
        try:
            calls = [brain._Call({"name": "zz_slow", "args": {}}) for _ in range(3)]
            begin = time.perf_counter()
            outputs = brain._run_tools(calls, None)
            self.assertLess(time.perf_counter() - begin, 0.8)  # not 0.9s one after another
            self.assertEqual(len(set(outputs)), 3)
        finally:
            del skills.SKILLS["zz_slow"]

    def test_tool_call_then_answer(self):
        self.use(turn(call("flip_coin", {}, "t1"), call("get_time_and_date", {}, "t2")),
                 turn(text("Heads, and it's morning.")))
        seen = []
        reply = brain.ask("flip a coin and tell me the time", on_tool=lambda n, a: seen.append(n))
        self.assertEqual(reply, "Heads, and it's morning.")
        self.assertEqual(seen, ["flip_coin", "get_time_and_date"])
        # both results go back together, in one message, matching the ids
        results = [p["functionResponse"] for p in self.requests[1][-1]["parts"]]
        self.assertEqual([r["id"] for r in results], ["t1", "t2"])
        self.assertTrue(results[1]["response"]["result"].startswith("It's "))
        self.assertEqual([m["role"] for m in brain._history], ["user", "model", "user", "model"])

    def test_risky_tool_is_cancelled_without_confirmation(self):
        self.use(turn(call("power_action", {"action": "shutdown"})), turn(text("Okay, I won't.")))
        brain.ask("shut down")
        result = self.requests[1][-1]["parts"][0]["functionResponse"]["response"]["result"]
        self.assertEqual(result, "Okay, I've cancelled that.")

    def test_error_before_answer_drops_prompt(self):
        import urllib.error
        self.use(urllib.error.URLError("offline"))
        self.assertIn("can't connect", brain.ask("hello"))
        self.assertEqual(brain._history, [])

    def test_runaway_loop_stops(self):
        self.use(*[turn(call("flip_coin", {}))] * brain.MAX_TOOL_ROUNDS)
        self.assertIn("more steps", brain.ask("keep flipping"))
        self.assertEqual(brain._history[-1]["role"], "user")  # every tool call got a result
        self.assertEqual(len(self.requests), brain.MAX_TOOL_ROUNDS)


if __name__ == "__main__":
    unittest.main()
