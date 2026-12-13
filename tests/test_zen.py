"""Offline tests for Zen's skills and command router.

Run from the zen folder:  python -m unittest discover tests -v
No microphone, internet or Claude credentials needed.
"""

import json
import os
import re
import sys
import tempfile
import time
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import skills  # noqa: E402
import router  # noqa: E402


class TempData(unittest.TestCase):
    """Point Zen's data folder at a throwaway directory for each test."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self._old = skills.DATA_DIR
        skills.DATA_DIR = self.tmp.name

    def tearDown(self):
        skills.DATA_DIR = self._old
        self.tmp.cleanup()


class TestToolDefinitions(unittest.TestCase):
    def test_tools_are_valid_for_claude(self):
        tools = skills.tool_definitions()
        names = [t["name"] for t in tools]
        self.assertGreaterEqual(len(tools), 50)
        self.assertEqual(len(names), len(set(names)))
        for t in tools:
            self.assertRegex(t["name"], r"^[a-zA-Z0-9_-]{1,64}$")
            self.assertTrue(t["description"])
            schema = t["input_schema"]
            self.assertEqual(schema["type"], "object")
            for req in schema["required"]:
                self.assertIn(req, schema["properties"], t["name"])
            for name, prop in schema["properties"].items():
                self.assertIn("type", prop, f"{t['name']}.{name}")

    def test_every_route_points_at_a_real_skill(self):
        for _, name, fixed, ask, _ in router.ROUTES:
            if name == "open_anything":
                continue
            self.assertIn(name, skills.SKILLS)
            params = skills.SKILLS[name].params
            for key in list(fixed) + list(ask):
                self.assertIn(key, params, f"{name}: {key}")


class TestRouter(unittest.TestCase):
    CASES = [
        ("what time is it", "get_time_and_date", {}),
        ("Zen, what's the date today?", "get_time_and_date", {}),
        ("open notepad", "open_anything", {"name": "notepad"}),
        ("please open my portfolio", "open_anything", {"name": "my portfolio"}),
        ("close chrome", "close_app", {"name": "chrome"}),
        ("open the camera", "open_camera", {}),
        ("close camera", "close_camera", {}),
        ("take a selfie", "take_photo", {}),
        ("take a screenshot", "take_screenshot", {}),
        ("weather in lahore", "weather", {"city": "lahore"}),
        ("what's the weather like in karachi today", "weather", {"city": "karachi"}),
        ("what's the weather", "weather", {}),
        ("karachi weather", "weather", {"city": "karachi"}),
        ("forecast for islamabad", "weather_forecast", {"city": "islamabad"}),
        ("tell me the news", "news", {}),
        ("news about cricket", "news", {"topic": "cricket"}),
        ("set a timer for 5 minutes", "set_timer", {"minutes": 5}),
        ("set a timer for 30 seconds", "set_timer", {"minutes": 0.5}),
        ("start a 10 minute timer", "set_timer", {"minutes": 10}),
        ("remind me to drink water in 20 minutes", "set_reminder", {"message": "drink water", "minutes": 20}),
        ("remind me in 1 hour to call ammi", "set_reminder", {"message": "call ammi", "minutes": 60}),
        ("set an alarm for 7:30 am", "set_alarm", {"time": "7:30 am"}),
        ("play shape of you on youtube", "play_on_youtube", {"query": "shape of you"}),
        ("search lofi music on youtube", "youtube_search", {"query": "lofi music"}),
        ("play music", "play_local_music", {}),
        ("pause the music", "media_control", {"action": "play_pause"}),
        ("next song", "media_control", {"action": "next"}),
        ("volume up", "set_volume", {"action": "up"}),
        ("turn the volume down", "set_volume", {"action": "down"}),
        ("mute", "set_volume", {"action": "mute"}),
        ("set brightness to 60", "set_brightness", {"level": "60"}),
        ("switch the window", "window_action", {"action": "switch"}),
        ("shut down the computer", "power_action", {"action": "shutdown"}),
        ("lock my laptop", "lock_computer", {}),
        ("system info", "system_status", {}),
        ("how much battery is left", "battery_status", {}),
        ("what's my ip address", "network_info", {}),
        ("where am i", "my_location", {}),
        ("meaning of serendipity", "define_word", {"word": "serendipity"}),
        ("translate good morning into urdu", "translate", {"text": "good morning", "language": "urdu"}),
        ("convert 100 dollars to rupees", "convert_currency", {"amount": "100", "from_currency": "dollars", "to_currency": "rupees"}),
        ("calculate 25 times 4", "calculate", {"expression": "25 times 4"}),
        ("what is 15 plus 27", "calculate", {"expression": "15 plus 27"}),
        ("tell me a joke", "tell_joke", {}),
        ("flip a coin", "flip_coin", {}),
        ("add buy milk to my to do list", "add_task", {"task": "buy milk"}),
        ("add task finish assignment", "add_task", {"task": "finish assignment"}),
        ("show my tasks", "list_tasks", {}),
        ("complete task 2", "complete_task", {"which": "2"}),
        ("take a note that the exam is on monday", "save_note", {"text": "the exam is on monday"}),
        ("read my notes", "read_notes", {}),
        ("remember that my favourite colour is purple", "remember", {"fact": "my favourite colour is purple"}),
        ("what do you remember", "recall", {}),
        ("what do you remember about my startup", "recall", {"query": "startup"}),
        ("what do you know about my exam", "recall", {"query": "exam"}),
        ("do you remember my birthday", "recall", {"query": "birthday"}),
        ("send a whatsapp message to ammi saying i'm on my way", "send_whatsapp", {"to": "ammi", "message": "i'm on my way"}),
        ("read my clipboard", "read_clipboard", {}),
        ("search wikipedia for alan turing", "wikipedia_summary", {"topic": "alan turing"}),
        ("find the file named resume", "find_file", {"name": "resume"}),
        ("search for best python courses", "google_search", {"query": "best python courses"}),
        ("what can you do", "capabilities", {}),
        ("good morning", "daily_briefing", {}),
        ("brief me", "daily_briefing", {}),
        ("study mode", "start_routine", {"name": "study"}),
        ("start coding mode", "start_routine", {"name": "coding"}),
        ("turn on dark mode", "dark_mode", {"on": True}),
        ("turn off dark mode", "dark_mode", {"on": False}),
        ("light mode", "dark_mode", {"on": False}),
        ("start a focus session", "start_focus", {}),
        ("start a focus session for 25 minutes on Physics", "start_focus", {"minutes": "25", "task": "Physics"}),
        ("start a study session on maths homework for 40 minutes", "start_focus", {"minutes": "40", "task": "maths homework"}),
        ("start a focus session for 30 minutes", "start_focus", {"minutes": "30"}),
        ("start a focus session now", "start_focus", {}),
        ("show my memories", "memory_palace", {}),
        ("open the memory palace", "memory_palace", {}),
        ("close memory palace", "close_memory_palace", {}),
        ("show me everything about my startup idea", "memory_tour", {"topic": "my startup idea"}),
        ("how's my garden", "focus_garden", {}),
        ("focus for 45 minutes", "start_focus", {"minutes": "45"}),
        ("stop the focus session", "stop_focus", {}),
        ("how long did i study today", "focus_stats", {"period": "today"}),
        ("show my routines", "list_routines", {}),
    ]

    def test_cases(self):
        for text, skill, args in self.CASES:
            with self.subTest(text=text):
                cmd = router.route(text)
                self.assertIsNotNone(cmd, text)
                self.assertEqual(cmd.skill, skill)
                for k, v in args.items():
                    self.assertEqual(cmd.args.get(k), v)

    def test_missing_arguments_are_asked_for(self):
        cmd = router.route("add a task")
        self.assertEqual(cmd.ask, {"task": "What's the task?"})
        cmd = router.route("translate")
        self.assertEqual(set(cmd.ask), {"text", "language"})

    def test_questions_go_to_claude(self):
        for text in ["who won the cricket world cup in 1992",
                     "write a poem about rain",
                     "explain recursion simply",
                     "what do you know about quantum physics",
                     "it's about time"]:
            with self.subTest(text=text):
                self.assertIsNone(router.route(text))


class TestMaths(unittest.TestCase):
    def test_calculate(self):
        self.assertEqual(skills.calculate("25 times 4"), "The answer is 100.")
        self.assertEqual(skills.calculate("what is 15 plus 27"), "The answer is 42.")
        self.assertEqual(skills.calculate("10 divided by 4"), "The answer is 2.5.")
        self.assertEqual(skills.calculate("2^10"), "The answer is 1024.")
        self.assertEqual(skills.calculate("square root of 144"), "The answer is 12.")
        self.assertEqual(skills.calculate("15 percent of 2400"), "The answer is 360.")
        self.assertIn("x = -2 or 2", skills.calculate("x**2 - 4 = 0"))

    def test_calculate_rejects_code(self):
        for bad in ["__import__('os').system('dir')", "open('secret.txt').read()", "exec('1')"]:
            self.assertIn("only calculate", skills.calculate(bad))


class TestProductivity(TempData):
    def test_tasks(self):
        skills.add_task("buy milk")
        skills.add_task("finish assignment")
        self.assertIn("2. finish assignment", skills.list_tasks())
        self.assertIn("buy milk", skills.complete_task("1"))
        self.assertIn("finish assignment", skills.complete_task("assignment"))
        self.assertEqual(skills.list_tasks(), "Your to-do list is empty.")

    def test_notes(self):
        self.assertEqual(skills.read_notes(), "You don't have any notes yet.")
        skills.save_note("exam on monday")
        self.assertIn("exam on monday", skills.read_notes())

    def test_memory(self):
        skills.remember("Warda's favourite colour is purple")
        skills.remember("Warda's birthday is in March")
        self.assertIn("March", skills.recall("birthday"))
        self.assertNotIn("purple", skills.recall("birthday"))
        self.assertIn("forgotten 1", skills.forget("purple"))
        self.assertNotIn("purple", skills.recall())

    def test_risky_skills_need_confirmation(self):
        skills.add_task("keep me")
        old = skills.confirm
        try:
            skills.confirm = lambda q: False
            self.assertIn("cancelled", skills.run("clear_tasks"))
            self.assertIn("keep me", skills.list_tasks())
            skills.confirm = lambda q: True
            skills.run("clear_tasks")
            self.assertEqual(skills.list_tasks(), "Your to-do list is empty.")
        finally:
            skills.confirm = old


class TestRoutinesAndFocus(TempData):
    def test_custom_routine(self):
        self.assertIn("Saved", skills.create_routine("Chill", [{"skill": "flip_coin"}, {"skill": "roll_dice", "args": {"sides": 6}}]))
        result = skills.start_routine("chill mode")
        self.assertIn("Chill mode on", result)
        self.assertIn("You rolled", result)
        self.assertIn("chill", skills.list_routines())
        self.assertIn("can't be used", skills.create_routine("loop", [{"skill": "start_routine"}]))
        self.assertIn("Deleted", skills.delete_routine("chill"))

    def test_routine_in_plain_words(self):
        # how people (and the AI brain) describe a routine: plain commands, no skill names
        self.assertIn("3 steps", skills.create_routine("Lucky", "flip a coin, roll a dice and then what time is it"))
        steps = skills._routines()["lucky"]
        self.assertEqual([s[0] for s in steps], ["flip_coin", "roll_dice", "get_time_and_date"])
        self.assertIn("4 steps", skills.create_routine("Gaming", ["open zz-not-a-real-app", "open youtube", "open downloads", "volume up"]))
        self.assertEqual([s[0] for s in skills._routines()["gaming"]], ["open_app", "open_website", "open_folder", "set_volume"])
        self.assertIn("don't know how", skills.create_routine("Odd", ["dance the tango with me"]))
        import brain
        # every tool's inputs are in a form Gemini accepts (no free-form objects)
        self.assertNotIn('"OBJECT", "description"', json.dumps(brain._tools()))

    def test_focus_session(self):
        try:
            self.assertIn("started", skills.start_focus(minutes=25, task="maths"))
            self.assertIn("already", skills.start_focus())
            skills._focus["start"] -= __import__("datetime").timedelta(minutes=30)  # pretend 30 minutes passed
            self.assertIn("30 minutes", skills.stop_focus())
            self.assertIn("30 minutes", skills.focus_stats("today"))
        finally:
            skills.cancel_reminders()

    def test_reminders_survive_restart(self):
        try:
            skills.set_reminder("stretch", 30)
            saved = skills._load_json("reminders.json", [])
            self.assertEqual(saved[0]["message"], "Reminder: stretch")
            for e in list(skills._timers):  # simulate closing Zen
                e["timer"].cancel()
            skills._timers.clear()
            self.assertEqual(skills.restore_reminders(), 0)
            self.assertIn("stretch", skills.list_reminders())
        finally:
            skills.cancel_reminders()

    def test_missed_reminder_is_announced(self):
        skills._save_json("reminders.json", [{"due": "2020-01-01T09:00:00", "message": "Reminder: old one"}])
        self.assertEqual(skills.restore_reminders(), 1)
        self.assertIn("old one", skills.announcements.get_nowait())


class TestRun(unittest.TestCase):
    def test_unknown_and_missing(self):
        self.assertIn("don't have a skill", skills.run("make_coffee"))
        self.assertEqual(skills.run("define_word"), "I need the word for that.")

    def test_errors_become_sentences(self):
        def broken():
            raise ValueError("boom")
        self.assertEqual(skills.call(broken), "Sorry, that didn't work: boom")

    def test_missing_package_message(self):
        def needs_package():
            import not_a_real_package  # noqa: F401
        self.assertIn("pip install not_a_real_package", skills.call(needs_package))


class TestName(unittest.TestCase):
    def test_wake_name_spotting(self):
        from listener import after_name
        self.assertEqual(after_name("Hey Zen what's the time"), "what's the time")
        self.assertEqual(after_name("okay xen, open notepad"), "open notepad")
        self.assertEqual(after_name("Hey Zen"), "")
        self.assertIsNone(after_name("buy a dozen eggs"))
        self.assertIsNone(after_name("the citizen app"))
        self.assertIsNone(after_name(""))

    def test_offline_spotter_reads_recogniser_results(self):
        import json
        from listener import NameSpotter

        class FakeRecogniser:
            """Stands in for Vosk: every chunk 'finishes' a phrase made of these words."""
            def __init__(self, words):
                self.words = words
            def AcceptWaveform(self, frame):
                return True
            def Result(self):
                return json.dumps({"result": [{"word": w} for w in self.words]})

        def spot(words):
            s = NameSpotter.__new__(NameSpotter)  # skip loading the real speech model
            s.phrase, s.heard, s.said_more = bytearray(), b"", False
            s.rec = FakeRecogniser(words)
            return s.feed(b"\0\0" * 1280), s.said_more, s.heard

        self.assertEqual(spot(["hey", "zen"])[:2], (True, False))           # just "Hey Zen"
        self.assertEqual(spot(["hey", "zen", "[unk]", "[unk]"])[:2], (True, True))  # + a command
        self.assertEqual(spot(["zen", "zen"])[:2], (True, False))
        self.assertEqual(spot(["seven", "[unk]"])[:2], (False, False))      # a soundalike
        self.assertEqual(spot([])[:2], (False, False))
        self.assertEqual(len(spot(["zen"])[2]), 2560)  # keeps the phrase's audio for Google

    def test_router_ignores_the_name(self):
        self.assertEqual(router.route("hey zen, what time is it").skill, "get_time_and_date")
        cmd = router.route("Zen, add Finish AI assignment to my to do list")
        self.assertEqual(cmd.args["task"], "Finish AI assignment")
        cmd = router.route("hey zen zen mode")
        self.assertEqual((cmd.skill, cmd.args["name"]), ("start_routine", "zen"))
        cmd = router.route("zen mode")
        self.assertEqual((cmd.skill, cmd.args["name"]), ("start_routine", "zen"))


class TestSentenceSplitter(unittest.TestCase):
    def test_speaks_whole_sentences_as_they_arrive(self):
        from voice import SentenceSplitter
        s = SentenceSplitter()
        out = []
        for chunk in ["It's 3", ".5 degrees in Lah", "ore. Take a ", "jacket! Also", " bring water"]:
            out += s.feed(chunk)
        self.assertEqual(out, ["It's 3.5 degrees in Lahore.", "Take a jacket!"])
        self.assertEqual(s.flush(), ["Also bring water"])


class TestHelpers(unittest.TestCase):
    def test_parse_clock(self):
        self.assertEqual(skills._parse_clock("7:30 am"), (7, 30))
        self.assertEqual(skills._parse_clock("7:30 p.m"), (19, 30))
        self.assertEqual(skills._parse_clock("12 am"), (0, 0))
        self.assertEqual(skills._parse_clock("19:05"), (19, 5))
        self.assertIsNone(skills._parse_clock("25:00"))

    def test_time_text(self):
        self.assertTrue(re.match(r"It's \d{1,2}:\d\d [AP]M on \w+, \d{1,2} \w+ \d{4}\.", skills.get_time_and_date()))


if __name__ == "__main__":
    unittest.main()


class TestBridge(unittest.TestCase):
    """The local link the Unity frontend talks to."""

    def test_commands_in_and_events_out(self):
        import json
        import socket
        import bridge
        b = bridge.Bridge(port=0)  # any free port
        import threading
        threading.Thread(target=b._accept_loop, daemon=True).start()
        b.send("state", "idle")                   # sent before the app connects...
        c = socket.create_connection(("127.0.0.1", b.port), timeout=3)
        f = c.makefile("rb")
        self.assertEqual(json.loads(f.readline()), {"type": "state", "data": "idle"})  # ...replayed on connect
        b.send("zen", "Hello")
        msg = json.loads(f.readline())
        self.assertEqual((msg["type"], msg["data"]), ("zen", "Hello"))
        self.assertRegex(msg["at"], r"^\d\d:\d\d$")
        # a screen that connects later gets the conversation so far, marked as a replay
        late_sock = socket.create_connection(("127.0.0.1", b.port), timeout=3)
        late = late_sock.makefile("rb")
        replay = json.loads(late.readline())
        self.assertEqual((replay["data"], replay["replay"]), ("Hello", True))
        late.close()
        late_sock.close()
        c.sendall(b'{"type": "command", "text": " study mode "}\nnot json\n')
        self.assertEqual(b.inbox.get(timeout=3), "study mode")
        f.close()
        c.close()
        for conn in list(b.clients):
            conn.close()
        b.server.close()

    def test_tool_events_carry_their_kind(self):
        import json
        import bridge
        b = bridge.Bridge(port=0)
        b.server.close()
        b.ui("tool", "web_search")  # used to fail: "got multiple values for argument 'kind'"
        msg = json.loads(b.history[-1])
        self.assertEqual((msg["type"], msg["data"], msg["kind"]), ("tool", "web_search", "search"))

    def test_a_screen_that_hangs_up_at_once_does_not_stop_the_bridge(self):
        import bridge
        b = bridge.Bridge(port=0)
        b.server.close()
        b.send("state", "idle")  # something to replay

        class Gone:
            closed = False
            def setsockopt(self, *args): pass
            def sendall(self, data): raise ConnectionAbortedError(10053, "aborted")
            def close(self): self.closed = True

        gone = Gone()
        arrivals = [gone]

        class Server:
            def accept(self):
                if arrivals:
                    return arrivals.pop(), None
                raise OSError("closed")

        b.server = Server()
        b._accept_loop()  # used to crash here, and no screen could ever connect again
        self.assertTrue(gone.closed)
        self.assertNotIn(gone, b.clients)


class TestFrontendFeatures(TempData):
    """Data the Unity frontend shows: loudness, processes, focus, skills, push-to-talk, tasks."""

    def test_loudness(self):
        import array
        from voice import _loudness
        self.assertEqual(_loudness(array.array("h")), 0.0)
        self.assertEqual(_loudness(array.array("h", [0] * 960)), 0.0)
        loud = _loudness(array.array("h", [12000, -12000] * 480))
        self.assertEqual(loud, 1.0)
        self.assertTrue(0 < _loudness(array.array("h", [1500, -1500] * 480)) < 0.5)

    def test_listen_and_complete_task_messages(self):
        import bridge
        import zen
        self.assertEqual(bridge.LISTEN, zen.LISTEN)
        b = bridge.Bridge(port=0)
        b.handle(b'{"type": "listen"}')
        self.assertEqual(b.inbox.get_nowait(), zen.LISTEN)
        skills.run("add_task", {"task": "first"})
        skills.run("add_task", {"task": "second"})
        sent = []
        b.send = lambda kind, data=None, **extra: sent.append((kind, data))
        b._complete_task(2)
        self.assertEqual([t["task"] for t in skills._load_json("todo.json", [])], ["first"])
        self.assertIn(("tasks", ["first"]), sent)
        b._complete_task("not a number")  # ignored
        b.server.close()

    def test_panel_data(self):
        import bridge
        names = [s["name"] for s in bridge.skill_list()]
        self.assertIn("weather", names)
        self.assertEqual(bridge.focus_status(), {"active": False})
        rows = bridge.top_processes(3)
        self.assertLessEqual(len(rows), 3)
        self.assertTrue(all({"name", "cpu", "mem"} <= set(r) for r in rows))


class TestMind(TempData):
    """Emotion tagging, the memory palace map, the event bus and the focus garden."""

    def test_emotion(self):
        import mind
        happy = mind.emotion("Great work, that's finished!")
        self.assertGreater(happy["valence"], 0.3)
        self.assertIn(happy["mood"], ("happy", "excited"))
        unsure = mind.emotion("I'm not sure, maybe it's on Tuesday?")
        self.assertLess(unsure["confidence"], 0.6)
        self.assertEqual(unsure["mood"], "unsure")
        self.assertEqual(mind.emotion("")["mood"], "calm")

    def test_memory_map_clusters_related_memories(self):
        import math
        import mind
        for fact in ["my startup idea is an app for study groups",
                     "the startup app needs a study group chat",
                     "investors for the startup app meet in march",
                     "my sister's birthday is on 4 may",
                     "my favourite food is biryani"]:
            skills.run("remember", {"fact": fact})
        stars = {s["id"]: s for s in mind.memory_map()}
        self.assertEqual(len(stars), 5)
        dist = lambda a, b: math.dist((stars[a]["x"], stars[a]["y"], stars[a]["z"]), (stars[b]["x"], stars[b]["y"], stars[b]["z"]))
        startup = dist("m0", "m1")
        self.assertLess(startup, dist("m0", "m4"))      # startup memories sit closer together
        self.assertGreater(stars["m3"]["importance"], stars["m4"]["importance"] - 0.01)  # birthdays matter
        self.assertEqual([m["id"] for m in mind.about("startup")], ["m0", "m1", "m2"])
        self.assertIn("m3", mind.related("When is my sister's birthday?"))

    def test_event_bus_and_tour(self):
        events = []
        skills.frontend["send"] = lambda kind, data=None, **extra: events.append((kind, data, extra))
        try:
            skills.run("remember", {"fact": "my startup idea is a study app"})
            skills.run("remember", {"fact": "the startup pitch is on friday"})
            say = skills.run("memory_tour", {"topic": "startup"})
            self.assertIn("Today: my startup idea is a study app.", say)
            self.assertIn(("palace_tour", ["m0", "m1"], {"topic": "startup"}), events)
            skills.run("recall", {"query": "pitch"})
            self.assertIn(("memory_recalled", ["m1"], {}), events)
            skills.run("memory_palace")
            self.assertIn(("view", "palace", {}), events)
        finally:
            skills.frontend["send"] = None
        skills.publish("view", "core")  # no frontend: quietly ignored

    def test_focus_garden_grows_and_wilts(self):
        import datetime
        self.assertEqual(skills.garden_status(), {"growth": 0, "wilt": 0.0, "open": 0})
        skills.run("add_task", {"task": "read chapter 3"})
        self.assertIn("garden grew", skills.run("complete_task", {"which": "1"}))
        self.assertEqual(skills.garden_status()["growth"], 1)
        old = (datetime.date.today() - datetime.timedelta(days=9)).isoformat()
        skills._save_json("todo.json", [{"task": "avoided task", "added": old}])
        self.assertEqual(skills.garden_status()["wilt"], 1.0)

    def test_tool_kinds_and_sky(self):
        import bridge
        import mind
        self.assertEqual(mind.tool_kind("web_search"), "search")
        self.assertEqual(mind.tool_kind("recall"), "memory")
        self.assertEqual(mind.tool_kind("send_whatsapp"), "message")
        self.assertEqual(bridge.sky_of("light rain, 18 degrees"), "rain")
        self.assertEqual(bridge.sky_of("thunderstorm with rain"), "storm")
        self.assertEqual(bridge.sky_of("clear sky"), "clear")


class TestLife(TempData):
    """Life and trust tools: predictions, rulebook, forgetting, incognito, capsules, people, budget, why."""

    def setUp(self):
        super().setUp()
        import life
        import voice
        self.life = life
        life._private["on"] = False
        life._quiet["on"] = False
        life._pending.update(kind=None, id=None, until=0)
        life._traces.clear()
        self._cache = voice.CACHE_DIR
        voice.CACHE_DIR = os.path.join(self.tmp.name, "voice_cache")
        voice.PRIVATE = False
        self._confirm = skills.confirm
        self.asked = []
        skills.confirm = lambda q: self.asked.append(q) or False
        while not skills.announcements.empty():
            skills.announcements.get()

    def tearDown(self):
        import voice
        voice.CACHE_DIR = self._cache
        voice.PRIVATE = False
        self.life._private["on"] = False
        self.life._quiet["on"] = False
        skills.confirm = self._confirm
        while not skills.announcements.empty():
            skills.announcements.get()
        super().tearDown()

    def say(self, text):
        command = router.route(text)
        self.assertIsNotNone(command, text)
        return router.execute(command)

    def test_dates_in_words(self):
        import datetime
        sunday = datetime.date(2026, 12, 13)
        cases = {"by friday": datetime.date(2026, 12, 18), "tomorrow": datetime.date(2026, 12, 14),
                 "in 3 days": datetime.date(2026, 12, 16), "in two weeks": datetime.date(2026, 12, 27),
                 "on 1 january": datetime.date(2027, 1, 1), "december 20th": datetime.date(2026, 12, 20),
                 "next sunday": datetime.date(2026, 12, 20), "the end of the month": datetime.date(2026, 12, 31),
                 "2027-03-05": datetime.date(2027, 3, 5)}
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.life.parse_when(text, today=sunday)[0], want)
        self.assertIsNone(self.life.parse_when("when I get my first salary", today=sunday)[0])
        self.assertIsNone(self.life.parse_when("I may be late", today=sunday)[0])

    def test_prediction_ledger_and_calibration(self):
        self.assertIn("ledger", self.say("I predict I'll finish the report by friday"))
        self.assertIn("80% confidence", self.say("I'm 80% sure that Ali will win the hackathon"))
        self.say("my prediction about the report came true")
        self.say("my prediction about the hackathon was wrong")
        s = self.life.ledger_status()
        self.assertEqual((s["resolved"], s["hits"], s["open"]), (2, 1, 0))
        self.assertEqual(s["score"], 60)   # 100% sure and right (error 0) + 80% sure and wrong (error 0.8)
        self.assertIn("1 of your 2", self.say("how accurate am i"))

    def test_due_prediction_is_asked_and_answered(self):
        import datetime
        skills._save_json("predictions.json", [{"id": 1, "claim": "I'll finish the essay", "made": "2026-01-01",
                                                "due": "2026-01-02", "confidence": None, "outcome": None}])
        self.life.tick()
        self.assertIn("Did it come true", skills.announcements.get_nowait())
        self.assertIsNone(self.life.answer_pending("what's the weather"))   # not an answer: leave it
        self.assertIn("came true", self.life.answer_pending("yes"))
        self.assertTrue(skills._load_json("predictions.json", [])[0]["outcome"])
        self.assertIsNone(self.life.answer_pending("yes"))   # only once
        self.life.tick()   # asked already today: no repeat
        self.assertTrue(skills.announcements.empty() or "Did it" not in skills.announcements.get_nowait())
        del datetime

    def test_rulebook(self):
        self.say("never send whatsapp messages to my boss without asking")
        self.say("never shut down the computer")
        self.say("don't spend over 1000 rupees")
        self.assertEqual([r["kind"] for r in self.life.rule_list()], ["ask", "never", "limit"])
        # asking rule: Zen asks, and the "no" stops it
        self.assertIn("left it", skills.run("send_whatsapp", {"to": "boss", "message": "hi"}))
        self.assertIn("never send whatsapp messages to my boss", self.asked[-1])
        # the rule is about the boss, so messaging Ali is not affected by it (send_whatsapp still confirms itself)
        self.assertIsNone(self.life.check_rules("send_whatsapp", {"to": "ali", "message": "hi"}))
        self.assertIn("rulebook says", skills.run("power_action", {"action": "shutdown"}))
        self.assertIsNone(self.life.check_rules("open_app", {"name": "notepad"}))
        self.assertIsNone(self.life.check_rules("get_time_and_date", {}))
        self.assertIn("2 rules", self.say("delete rule 3") and self.say("show my rules"))

    def test_rules_apply_to_claude_tools_too(self):
        import brain
        self.say("never close apps")
        # a made-up app name, so even a failing test can't close anything real
        call = type("Call", (), {"name": "close_app", "input": {"name": "zz-not-a-real-app"}})()
        self.assertIn("rulebook", brain._run_tools([call], None)[0])
        self.assertIn("rulebook", skills.run("power_action", {"action": "shutdown"}) if self.say("never shut down the computer") else "")

    def test_forget_that_really_deletes(self):
        import voice
        self.say("remember that my favourite food is biryani")
        os.makedirs(voice.CACHE_DIR)
        for key, said in (("a1", "I remember: my favourite food is biryani."), ("b2", "Good morning")):
            with open(os.path.join(voice.CACHE_DIR, key + ".mp3"), "wb") as f:
                f.write(b"x")
            voice._remember_phrase(key, said)
        sent = []
        skills.frontend["send"] = lambda kind, data=None, **extra: sent.append((kind, data))
        try:
            self.assertIn("forgotten 1", self.say("forget that"))
        finally:
            skills.frontend["send"] = None
        self.assertEqual(skills._load_json("memory.json", []), [])
        self.assertIn(("memory_forgotten", ["m0"]), sent)
        self.assertEqual(sorted(os.listdir(voice.CACHE_DIR)), ["b2.mp3", "index.json"])  # the spoken copy is gone too

    def test_incognito_keeps_nothing(self):
        import voice
        self.say("go incognito")
        self.assertTrue(voice.PRIVATE)
        self.assertIn("incognito", self.say("remember that my secret is cats"))
        self.assertIn("incognito", self.say("take a note that buy a gift"))
        self.assertIn("incognito", self.say("I predict it will rain tomorrow"))
        self.assertEqual(self.life.after_user_said("anything at all"), [])
        self.say("leave incognito")
        self.assertFalse(voice.PRIVATE)
        self.assertEqual(skills._load_json("memory.json", []), [])
        self.assertEqual(skills._load_json("predictions.json", []), [])

    def test_time_capsules(self):
        self.assertIn("sealed", self.say("time capsule: keep going you are doing great when I get my first salary"))
        self.assertIn("sealed", self.say("leave a message for my future self on 1 january saying happy new year"))
        self.assertIn("sealed", self.say("time capsule be kind to yourself if I mention quitting again"))
        capsules = skills._load_json("capsules.json", [])
        self.assertEqual([c["message"] for c in capsules], ["keep going you are doing great", "happy new year", "be kind to yourself"])
        self.assertIsNotNone(capsules[1]["date"])
        self.assertIn("3 sealed", self.say("how many time capsules"))
        # the sentence that seals a capsule mentions its condition, but mustn't open it
        self.assertEqual(self.life.after_user_said("time capsule: keep going you are doing great when I get my first salary"), [])
        self.assertEqual(self.life.after_user_said("I got my first salary today"), [])   # sealed seconds ago: not yet
        for c in capsules:
            c["sealed_at"] = 0   # pretend time has passed
        skills._save_json("capsules.json", capsules)
        self.assertEqual(self.life.after_user_said("what's the weather"), [])
        self.assertEqual(self.life.after_user_said("I got my first salary today"),
                         ["A time capsule just opened. You wrote this today, for 'when I get my first salary': keep going you are doing great"])
        self.assertEqual(len(self.life.after_user_said("I'm thinking about quitting my job")), 1)
        self.assertEqual(self.life.after_user_said("I got my first salary today"), [])  # already open
        capsules = skills._load_json("capsules.json", [])
        capsules[1]["date"] = "2026-01-01"   # pretend the day has come
        skills._save_json("capsules.json", capsules)
        self.life.tick()
        self.assertIn("happy new year", skills.announcements.get_nowait())

    def test_people_memory(self):
        self.say("remember that Ali's sister was in hospital")
        self.say("remember about sara that she just started a new job")
        self.assertIn("hospital", self.say("what do you know about ali"))
        self.assertIsNone(router.route("what do you know about quantum"))   # not a person Zen knows: Claude answers
        nudge = self.life.after_user_said("I'm meeting Ali for lunch")
        self.assertEqual(len(nudge), 1)
        self.assertIn("ask Ali", nudge[0])
        self.assertEqual(self.life.after_user_said("Ali says hi"), [])   # not again so soon
        self.assertIn("new job", self.life.after_user_said("Sara called")[0])

    def test_interrupt_budget(self):
        self.say("interrupt me at most 2 times a day")
        self.assertTrue(self.life.interrupt("one"))
        self.assertTrue(self.life.interrupt("two"))
        self.assertFalse(self.life.interrupt("three"))       # over budget: held back
        self.assertTrue(self.life.interrupt("your alarm", urgent=True))   # things you asked for always come through
        self.say("start quiet mode")
        self.assertFalse(self.life.interrupt("four"))
        self.say("quiet mode off")
        missed = self.say("what did i miss")
        self.assertIn("held back 2", missed)
        self.assertIn("three", missed)
        self.assertIn("all caught up", self.say("what did i miss"))

    def test_why_did_you_say_that(self):
        self.say("remember that my exam is on friday")
        self.life.trace_begin("what do you remember about my exam", "instant")
        self.say("what do you remember about my exam")
        self.life.trace_reply("I remember: my exam is on friday.")
        self.life.trace_begin("why did you say that", "instant")
        why = self.say("why did you say that")
        self.assertIn("built-in skills", why)
        self.assertIn("recall", why)
        self.assertIn("my exam is on friday", why)

    def test_anniversaries(self):
        import datetime
        today = datetime.date(2026, 12, 13)
        skills._save_json("memory.json", [{"fact": "my startup idea is a study app", "saved": "2026-09-13"},
                                          {"fact": "something else", "saved": "2026-09-14"}])
        skills._save_json("life.json", {"first_seen": "2026-09-04"})
        found = self.life.anniversaries(today)
        self.assertIn("It's been 100 days since we started working together.", found)
        self.assertIn("Three months ago today, you told me that my startup idea is a study app.", found)
        self.assertEqual(len(found), 2)

    def test_work_mode_is_a_routine(self):
        steps = [s[0] for s in skills._routines()["work"]]
        self.assertEqual(steps, ["play_on_youtube", "quiet_mode", "start_focus"])
        self.assertEqual(router.route("start work mode").args, {"name": "work"})


class TestEyeContact(unittest.TestCase):
    """The webcam is never opened here: a fake camera and a fake face finder stand in."""

    def setUp(self):
        import eyes
        self.eyes = eyes
        self.sent = []
        self.old_send = skills.frontend.get("send")
        skills.frontend["send"] = lambda kind, data=None, /, **extra: self.sent.append((kind, data))

    def tearDown(self):
        self.eyes.stop()
        skills.frontend["send"] = self.old_send

    def test_gaze_is_mirrored_and_clamped(self):
        self.assertEqual(self.eyes.to_gaze(0.5, 0.5), (0.0, 0.0))
        x, y = self.eyes.to_gaze(0.3, 0.4)     # your face on the left of the picture = you leaned to your right
        self.assertGreater(x, 0)
        self.assertGreater(y, 0)                # higher in the picture = up
        self.assertEqual(self.eyes.to_gaze(0.0, 1.0), (1.0, -1.0))

    def test_routes(self):
        for text in ("eye contact on", "turn on eye contact", "look at me"):
            with self.subTest(text=text):
                self.assertEqual(router.route(text).skill, "eye_contact")
                self.assertEqual(router.route(text).args, {"on": True})
        for text in ("eye contact off", "turn off eye contact", "stop looking at me"):
            with self.subTest(text=text):
                self.assertEqual(router.route(text).args, {"on": False})

    def test_follows_a_face_then_closes_the_camera(self):
        import threading

        class FakeCamera:
            released = False
            def read(self):
                return True, "frame"
            def release(self):
                self.released = True

        class FakeFinder:
            closed = False
            def __init__(self):
                self.spots = iter([(0.3, 0.5)] * 5)
            def find(self, frame):
                return next(self.spots, None)
            def close(self):
                self.closed = True

        camera, finder = FakeCamera(), FakeFinder()
        reply = self.eyes.start(finder=finder, camera=camera)
        self.assertIn("nothing is recorded", reply)
        self.assertTrue(self.eyes.is_on())
        self.assertIn("already on", self.eyes.start(finder=finder, camera=camera))
        deadline = threading.Event()
        for _ in range(40):
            if any(k == "gaze" for k, _ in self.sent):
                break
            deadline.wait(0.05)
        gazes = [d for k, d in self.sent if k == "gaze"]
        self.assertTrue(gazes and gazes[0]["seen"] and gazes[0]["x"] > 0)
        self.assertIn("webcam is closed", self.eyes.stop())
        self.assertFalse(self.eyes.is_on())
        self.assertTrue(camera.released and finder.closed)
        self.assertEqual(self.sent[-1], ("eyes", {"on": False}))

    def test_no_camera_is_a_friendly_message(self):
        class FakeFinder:
            def close(self):
                pass
        original = self.eyes._open_camera
        self.eyes._open_camera = lambda: None
        try:
            self.assertIn("couldn't open your webcam", self.eyes.start(finder=FakeFinder()))
        finally:
            self.eyes._open_camera = original
        self.assertFalse(self.eyes.is_on())

    def test_face_finder_runs_on_a_blank_frame(self):
        if not os.path.exists(self.eyes.MODEL):
            self.skipTest("face model not downloaded yet")
        import numpy
        finder = self.eyes.FaceFinder()
        try:
            self.assertIsNone(finder.find(numpy.zeros((360, 640, 3), dtype=numpy.uint8)))
        finally:
            finder.close()


class TestGeminiBrain(TempData):
    """A fake Gemini stands in, so these never use the internet or the free quota."""

    def setUp(self):
        super().setUp()
        import brain
        self.brain = brain
        brain.reset()
        self.old = (brain._request, brain._state.copy(), os.environ.get("GEMINI_API_KEY"))
        os.environ["GEMINI_API_KEY"] = "test-key-not-real"
        brain._state.update(model="gemini-test", backups=[], search=True, think={}, cool={}, mode="online")
        self.bodies, self.replies = [], []

        self.urls = []

        def fake(url, body=None, stream=False):
            self.urls.append(url)
            self.bodies.append(json.loads(json.dumps(body)))
            reply = self.replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            yield from reply
        brain._request = fake

    def tearDown(self):
        self.brain._request, state, key = self.old
        self.brain._state.clear()
        self.brain._state.update(state)
        if key is None:
            os.environ.pop("GEMINI_API_KEY", None)
        else:
            os.environ["GEMINI_API_KEY"] = key
        self.brain.reset()
        super().tearDown()

    @staticmethod
    def chunk(*parts, finish=None):
        cand = {"content": {"role": "model", "parts": list(parts)}}
        if finish:
            cand["finishReason"] = finish
        return {"candidates": [cand]}

    def test_streams_text(self):
        self.replies.append([self.chunk({"text": "Hello "}), self.chunk({"text": "Warda."}, finish="STOP")])
        heard = []
        self.assertEqual(self.brain.ask("hi", on_text=heard.append), "Hello Warda.")
        self.assertEqual("".join(heard), "Hello Warda.")
        body = self.bodies[0]
        self.assertEqual(body["contents"][0], {"role": "user", "parts": [{"text": "hi"}]})
        names = [f["name"] for f in body["tools"][0]["functionDeclarations"]]
        self.assertIn("add_task", names)
        self.assertEqual(len(names), len(skills.SKILLS))
        self.assertIn({"googleSearch": {}}, body["tools"])
        timer = next(f for f in body["tools"][0]["functionDeclarations"] if f["name"] == "set_timer")
        self.assertEqual(timer["parameters"]["type"], "OBJECT")
        clock = next(f for f in body["tools"][0]["functionDeclarations"] if f["name"] == "get_time_and_date")
        self.assertNotIn("parameters", clock)   # Gemini refuses an empty parameter list

    def test_uses_a_skill_then_answers(self):
        call = {"functionCall": {"name": "add_task", "args": {"task": "buy milk"}, "id": "c1"}, "thoughtSignature": "sig"}
        self.replies.append([self.chunk(call, finish="STOP")])
        self.replies.append([self.chunk({"text": "Added buy milk."}, finish="STOP")])
        used = []
        self.assertEqual(self.brain.ask("add buy milk", on_tool=lambda n, a: used.append(n)), "Added buy milk.")
        self.assertEqual(used, ["add_task"])
        self.assertIn("buy milk", skills.run("list_tasks"))
        second = self.bodies[1]["contents"]
        self.assertEqual(second[1], {"role": "model", "parts": [call]})   # signature kept unchanged
        result = second[2]["parts"][0]["functionResponse"]
        self.assertEqual((result["name"], result["id"]), ("add_task", "c1"))

    def test_screenshot_results_become_pictures(self):
        calls = [type("C", (), {"name": "look_at_screen", "id": None})()]
        out = [[{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": "QUJD"}},
                {"type": "text", "text": "This is the user's screen right now."}]]
        msg = self.brain._results_message(calls, out)
        self.assertEqual(msg["parts"][0]["functionResponse"]["response"]["result"], "This is the user's screen right now.")
        self.assertEqual(msg["parts"][1], {"inlineData": {"mimeType": "image/jpeg", "data": "QUJD"}})

    def test_friendly_errors(self):
        self.brain._state["search"] = False   # (with search on, a 429 first just turns search off)
        B = self.brain.BrainError
        cases = [(B(429, "quota"), "free Gemini questions"), (B(403, "denied"), "key was refused"),
                 (B(400, "API key not valid"), "key was refused"), (B(503, ""), "trouble"),
                 (__import__("urllib.error").error.URLError("offline"), "internet")]
        for error, words in cases:
            with self.subTest(words=words):
                self.replies.append(error)
                self.assertIn(words, self.brain.ask("hello"))
                self.assertEqual(self.brain._history, [])   # the unanswered question is dropped
                self.brain._state["cool"].clear()

    def test_retries_without_search_when_the_model_cant_mix_it(self):
        self.replies.append(self.brain.BrainError(400, "Tool use with function calling is unsupported with search"))
        self.replies.append([self.chunk({"text": "Fine."}, finish="STOP")])
        self.assertEqual(self.brain.ask("hello"), "Fine.")
        self.assertNotIn({"googleSearch": {}}, self.bodies[1]["tools"])

    def test_switches_model_when_the_free_allowance_runs_out(self):
        self.brain._state["backups"] = ["gemini-backup"]
        self.brain._state["search"] = False
        self.replies.append(self.brain.BrainError(429, "per minute", retry=40))
        self.replies.append([self.chunk({"text": "Still here."}, finish="STOP")])
        self.assertEqual(self.brain.ask("hello"), "Still here.")
        self.assertIn("gemini-test", self.urls[0])
        self.assertIn("gemini-backup", self.urls[1])
        # the main model rests for as long as Google asked, then is used again
        self.assertGreater(self.brain._state["cool"]["gemini-test"], time.time() + 30)
        self.assertEqual(self.brain._active(), "gemini-backup")
        self.brain._state["cool"]["gemini-test"] = 0
        self.assertEqual(self.brain._active(), "gemini-test")

    def test_all_models_resting_says_how_long(self):
        self.brain._state["search"] = False
        self.replies.append(self.brain.BrainError(429, "per minute", retry=30))
        reply = self.brain.ask("hello")
        self.assertIn("free Gemini questions", reply)
        self.assertRegex(reply, r"in (29|30) seconds")
        self.assertEqual(self.brain._history, [])

    def test_no_key_is_explained(self):
        os.environ.pop("GEMINI_API_KEY")
        os.environ.pop("GOOGLE_API_KEY", None)
        self.assertIn("GEMINI_API_KEY", self.brain.ask("hello"))
        self.assertEqual(self.bodies, [])

    def test_blocked_answer(self):
        self.replies.append([{"promptFeedback": {"blockReason": "SAFETY"}}])
        self.assertIn("can't help", self.brain.ask("something bad"))


class TestWebSearch(unittest.TestCase):
    """web_search reads results as text (nothing opens on screen); a fake page stands in for the web."""

    def test_reads_results_quietly(self):
        import urllib.request
        page = ("<a rel='nofollow' href='x' class='result-link'>2026 FIFA World Cup final</a>"
                "<td class='result-snippet'>Spain beat <b>Argentina</b> 1-0 after extra time.</td>"
                "<a href='y' class='result-link'>Other</a><td class='result-snippet'>More text &amp; more.</td>")

        class Response:
            def read(self):
                return page.encode()

        original, opened = urllib.request.urlopen, []
        urllib.request.urlopen = lambda req, timeout=None: (opened.append(req.full_url), Response())[1]
        try:
            out = skills.web_search("world cup final", count=2)
        finally:
            urllib.request.urlopen = original
        self.assertEqual(opened, ["https://lite.duckduckgo.com/lite/"])
        self.assertIn("2026 FIFA World Cup final: Spain beat Argentina 1-0 after extra time.", out)
        self.assertIn("More text & more.", out)


class TestPlaces(unittest.TestCase):
    """No internet: the map services are replaced with fakes."""

    def setUp(self):
        import places
        self.places = places
        self.saved = (places.position, places._overpass, places._osrm, places._nominatim, list(places._last_places))
        places.position = lambda fresh=False: (24.8700, 67.0600, 100.0, "windows")
        places._nominatim = lambda *a, **k: []   # never the real address service in tests
        places._last_places.clear()
        places._nearby_cache.clear()

    def tearDown(self):
        p = self.places
        p.position, p._overpass, p._osrm, p._nominatim, last = self.saved
        p._last_places[:] = last

    def test_categories(self):
        c = self.places.category_of
        self.assertEqual(c("food"), "food")
        self.assertEqual(c("restaurants"), "restaurant")
        self.assertEqual(c("is there a hospital"), "hospital")
        self.assertEqual(c("places"), "everything")
        self.assertEqual(c("universities"), "university")
        self.assertEqual(c("petrol pump"), "petrol")
        self.assertIsNone(c("zz unknown thing"))

    def test_nearby_lists_nearest_first(self):
        far = {"lat": 24.8800, "lon": 67.0600, "tags": {"name": "Far Pizza", "amenity": "restaurant", "cuisine": "pizza"}}
        near = {"lat": 24.8710, "lon": 67.0600, "tags": {"name": "Near Biryani", "amenity": "restaurant", "cuisine": "biryani"}}
        unnamed = {"lat": 24.8701, "lon": 67.0600, "tags": {"amenity": "restaurant"}}
        self.places._overpass = lambda *a, **k: [far, near, unnamed]
        out = skills.run("nearby_places", {"category": "food"})
        self.assertLess(out.index("Near Biryani"), out.index("Far Pizza"))
        self.assertIn("110 metres", out)
        self.assertIn("1.1 kilometres", out)
        self.assertIn("pizza places", skills.run("nearby_places", {"category": "pizza places"}))
        self.assertNotIn("Biryani", skills.run("nearby_places", {"category": "pizza places"}))

    def test_directions_to_a_listed_place(self):
        self.assertIn("Ask me what's nearby first", skills.run("directions", {"destination": "number 1"}))
        self.places._overpass = lambda *a, **k: [{"lat": 24.8710, "lon": 67.0600, "tags": {"name": "Cafe One", "amenity": "cafe"}}]
        skills.run("nearby_places", {"category": "cafe"})
        route = {"distance": 1500, "duration": 300, "legs": [{"steps": [
            {"maneuver": {"type": "depart"}, "name": "A Road"},
            {"maneuver": {"type": "turn", "modifier": "left"}, "name": "Tipu Sultan Road"},
            {"maneuver": {"type": "turn", "modifier": "right"}, "name": "سروس روڈ"}]}]}
        self.places._osrm = lambda mode, a, b: [route]
        old = os.environ.pop("TOMTOM_API_KEY", None)
        try:
            out = skills.run("directions", {"destination": "number 1", "mode": "walking"})
        finally:
            if old is not None:
                os.environ["TOMTOM_API_KEY"] = old
        self.assertIn("Cafe One is 1.5 kilometres away", out)
        self.assertIn("5 minutes on foot", out)
        self.assertIn("turn left onto Tipu Sultan Road, then turn right onto the next road", out)

    def test_routes(self):
        cases = [("food near me", "nearby_places"), ("nearest pharmacy", "nearby_places"),
                 ("directions to Frere Hall", "directions"), ("take me to the nearest atm", "directions"),
                 ("traffic to Saddar", "traffic"), ("show it on the map", "show_on_map")]
        for text, skill_name in cases:
            with self.subTest(text=text):
                self.assertEqual(router.route(text).skill, skill_name)
        self.assertEqual(router.route("how do I get to Frere Hall on foot").args["mode"], "walking")
        self.assertIsNone(router.route("what is the best way to learn python"))
        self.assertIsNone(router.route("how long is the movie"))
        cmd = router.route("how long to walk there")
        self.assertEqual((cmd.skill, cmd.args), ("directions", {"destination": "there", "mode": "walking"}))
        self.assertEqual(router.route("how long does it take to get to Clifton").args["destination"], "Clifton")

    def test_walk_there_means_the_last_place_on_foot(self):
        seen = []
        self.places._osrm = lambda mode, here, there: seen.append((mode, there)) or [
            {"distance": 700.0, "duration": 540.0, "legs": []}]
        self.places._last_target[:] = [("Springs Cafe", 24.872, 67.062)]
        reply = self.places.directions("walk there")
        self.assertEqual(seen, [("foot", (24.872, 67.062))])
        self.assertIn("Springs Cafe", reply)
        self.places._last_target.clear()
        self.assertIn("Where to", self.places.directions("there"))

    def test_news_topics(self):
        self.assertEqual(router.route("what's the latest news in tech").args, {"topic": "technology"})
        self.assertEqual(router.route("tech news").args, {"topic": "technology"})
        self.assertEqual(router.route("headlines").args, {})


class TestUserTestFixes(unittest.TestCase):
    """Bugs found by playing Warda against the real Zen."""

    def test_forecast_time_words_are_not_cities(self):
        for text in ("what's the weather forecast for this week", "weather tomorrow", "forecast"):
            with self.subTest(text=text):
                self.assertEqual(router.route(text).args, {})
        self.assertEqual(router.route("weather forecast in Islamabad this week").args, {"city": "Islamabad"})

    def test_note_after_a_colon(self):
        cmd = router.route("take a note: ask sir about the OS project deadline")
        self.assertEqual(cmd.args, {"text": "ask sir about the OS project deadline"})

    def test_currency_names(self):
        for name, code in (("pakistani rupees", "PKR"), ("US dollars", "USD"), ("dollars", "USD"),
                           ("saudi riyals", "SAR"), ("indian rupees", "INR"), ("british pounds", "GBP")):
            with self.subTest(name=name):
                self.assertEqual(skills._currency(name), code)

    def test_the_brain_hears_about_instant_answers(self):
        import brain
        brain.reset()
        brain.note_exchange("what time is it", "It's 5 PM.")
        prompt = brain._with_side_talk("summarise what we talked about")
        self.assertIn("what time is it", prompt)
        self.assertTrue(prompt.endswith("summarise what we talked about"))
        self.assertEqual(brain._with_side_talk("again"), "again")   # only passed on once
        brain.note_exchange("a", "b")
        brain.reset()
        self.assertEqual(brain._with_side_talk("x"), "x")


class TestRound3Fixes(unittest.TestCase):
    def test_reminder_at_a_clock_time(self):
        import datetime
        now = datetime.datetime(2026, 12, 13, 5, 35)   # a Sunday morning
        self.assertEqual(skills._parse_when("tomorrow at 9am", now), datetime.datetime(2026, 12, 14, 9, 0))
        self.assertEqual(skills._parse_when("tonight at 8", now), datetime.datetime(2026, 12, 13, 20, 0))
        self.assertEqual(skills._parse_when("at 5", now), datetime.datetime(2026, 12, 13, 17, 0))
        self.assertEqual(skills._parse_when("friday 5 pm", now), datetime.datetime(2026, 12, 18, 17, 0))
        self.assertEqual(skills._parse_when("5 am", now), datetime.datetime(2026, 12, 14, 5, 0))
        cmd = router.route("remind me tomorrow at 9am to submit the assignment")
        self.assertEqual((cmd.skill, cmd.args), ("set_reminder", {"at": "tomorrow at 9am", "message": "submit the assignment"}))
        cmd = router.route("remind me to call mom at 8 pm")
        self.assertEqual(cmd.args, {"message": "call mom", "at": "at 8 pm"})
        self.assertEqual(router.route("remind me to drink water in 10 minutes").args, {"message": "drink water", "minutes": 10})

    def test_two_commands_in_one_sentence(self):
        self.assertEqual(router.split_commands("set a timer for 10 minutes and add buy milk to my tasks"),
                         ["set a timer for 10 minutes", "add buy milk to my tasks"])
        for text in ("add bread and butter to my tasks", "take a note that bread and milk are finished",
                     "search for salt and pepper", "pros and cons of python"):
            with self.subTest(text=text):
                self.assertIsNone(router.split_commands(text))

    def test_malls_are_not_grocery_stores(self):
        import places
        self.assertEqual(places.category_of("shopping malls"), "mall")
        self.assertEqual(places.category_of("coffee shop"), "cafe")
        self.assertEqual(places.category_of("shops"), "shopping")


class TestDeadMicrophone(unittest.TestCase):
    """A muted or stolen microphone sends exact zeros: Zen reopens it, then says so."""

    def test_reopens_then_warns_then_recovers(self):
        import listener

        class FakeMic:
            opened = 0
            stream = None

            def __enter__(self):
                FakeMic.opened += 1
                return self

            def __exit__(self, *a):
                pass

        class FakeSR:
            Microphone = staticmethod(lambda **k: FakeMic())

        ear = listener.Listener.__new__(listener.Listener)
        ear.sr, ear.mic = FakeSR(), FakeMic()
        said = []
        ear.on_mic_problem = lambda message, quiet=False: said.append(message)
        silent = bytes(listener.FRAME * 2)
        frames = int(listener.Listener.DEAD_AFTER * 2 * listener.RATE / listener.FRAME) + 2
        for _ in range(frames):
            ear._watch_silence(silent)
        self.assertEqual(FakeMic.opened, 1)                 # reopened once after 4 s
        self.assertEqual(len(said), 1)                       # then warned once
        self.assertIn("mute", said[0])
        for _ in range(frames):
            ear._watch_silence(silent)
        self.assertEqual(len(said), 1)                       # never nags
        ear._watch_silence(b"\x02\x00" * listener.FRAME)   # a muted mic's faint hiss still counts as dead
        self.assertEqual(len(said), 1)
        voice = b"\x00\x04" * listener.FRAME                # peaks of 1024: someone talking
        for _ in range(6):                                   # half a second of real sound
            ear._watch_silence(voice)
        self.assertEqual(said[-1], "My microphone is working again.")
        ear._watch_silence(voice)
        self.assertEqual(len(said), 2)


class TestLearnMyVoice(unittest.TestCase):
    def test_learned_soundalike_wakes_only_after_hey(self):
        import listener
        self.assertEqual(listener.wake_index(["hey", "zen"]), 1)
        self.assertEqual(listener.wake_index(["hey", "then", "what", "time"], {"then"}), 1)
        self.assertIsNone(listener.wake_index(["and", "then", "we", "left"], {"then"}))   # no false wakes
        self.assertIsNone(listener.wake_index(["hey", "then"]))                           # not learned yet

    def test_route(self):
        import re
        pattern = r"\b(?:learn|train|recogni[sz]e|remember) my voice\b|\btrain (?:the |your )?wake ?word\b"
        for text in ("learn my voice", "recognize my voice", "train the wake word"):
            self.assertTrue(re.search(pattern, text))


class TestVoiceRound(unittest.TestCase):
    """From Warda speaking to Zen: what it heard vs what it did."""

    def test_from_my_place_is_not_part_of_the_name(self):
        import places
        asked = []
        saved = places._nominatim
        places._nominatim = lambda path, **k: asked.append(k.get("q")) or [{"name": "Lucky One Mall", "lat": "24.93", "lon": "67.09"}]
        try:
            for said in ("lucky one mall from my place", "lucky one mall from here", "lucky one mall from my"):
                asked.clear()
                self.assertEqual(places._resolve(said, (24.87, 67.07))[0], "Lucky One Mall")
                self.assertEqual(asked[0], "lucky one mall")
        finally:
            places._nominatim = saved

    def test_a_shop_inside_a_mall_means_the_mall(self):
        import places
        saved = places._nominatim

        def fake(path, q="", **k):
            if q == "lucky one":
                return [{"name": "Reebok - Lucky One Mall", "lat": "1", "lon": "1"},
                        {"name": "Shoe Planet - Lucky One Mall", "lat": "1", "lon": "1"}]
            return [{"name": "Lucky One Mall", "lat": "2", "lon": "2"}]
        places._nominatim = fake
        try:
            self.assertEqual(places._resolve("lucky one", (24.87, 67.07)), ("Lucky One Mall", 2.0, 2.0))
        finally:
            places._nominatim = saved

    def test_clothing_shops(self):
        import places
        for text in ("the nearest clothing shop near me", "boutiques", "shoe shop", "clothes"):
            self.assertEqual(places.category_of(text), "clothes")


class TestAccents(unittest.TestCase):
    def test_voice_follows_the_language(self):
        import os, tempfile, voice
        saved = (voice._CHOICE_FILE, voice.VOICE_CHOICE, voice.NEURAL_VOICE)
        voice._CHOICE_FILE = os.path.join(tempfile.mkdtemp(), "voice_choice.txt")
        voice.NEURAL_VOICE = ""
        try:
            self.assertEqual(voice.choose_voice("pakistani"), "male")
            self.assertEqual(voice.voice_for("Hello Warda"), "en-IN-PrabhatNeural")
            self.assertEqual(voice.voice_for("آپ کیسی ہیں"), "ur-PK-AsadNeural")
            self.assertEqual(voice.choose_voice("girl"), "female")
            self.assertEqual(voice.voice_for("آپ کیسی ہیں"), "ur-PK-UzmaNeural")
            self.assertIsNone(voice.choose_voice("robot"))
            self.assertEqual(voice.choose_voice("old"), "british")
            self.assertEqual(voice.voice_for("Hello Warda"), "en-GB-RyanNeural")
            self.assertEqual(router.route("change your voice to british").args, {"voice": "british"})
        finally:
            voice._CHOICE_FILE, voice.VOICE_CHOICE, voice.NEURAL_VOICE = saved

    def test_accented_name_wakes_only_after_hey(self):
        import listener
        self.assertEqual(listener.wake_index(["hey", "jen", "what"]), 1)
        self.assertEqual(listener.wake_index(["okay", "seen"]), 1)
        self.assertIsNone(listener.wake_index(["i", "have", "seen", "it"]))
        self.assertEqual(listener.after_name("زین ٹائم کیا ہے"), "ٹائم کیا ہے")


class TestKnowledge(TempData):
    """RAG over your own files. Keyword mode here, so no internet or Ollama is needed."""

    def setUp(self):
        super().setUp()
        import knowledge
        self.k = knowledge
        self.old_embedder = knowledge.embedder
        knowledge.embedder = lambda: None

    def tearDown(self):
        self.k.embedder = self.old_embedder
        super().tearDown()

    def write(self, name, text):
        os.makedirs(self.k.folder(), exist_ok=True)
        with open(os.path.join(self.k.folder(), name), "w", encoding="utf-8") as f:
            f.write(text)

    def test_chunks_overlap_and_cover_everything(self):
        text = " ".join(f"Sentence number {i} is about topic {i % 7}." for i in range(300))
        parts = self.k.chunks_of(text)
        self.assertGreater(len(parts), 5)
        self.assertTrue(all(len(p) <= self.k.CHUNK for p in parts))
        self.assertIn("Sentence number 299", parts[-1])

    def test_answers_from_the_right_file(self):
        self.write("os lecture 5.txt", "Deadlocks need four Coffman conditions: mutual exclusion, hold and wait, "
                                       "no preemption and circular wait. Quiz 2 is on 18 December.")
        self.write("recipes.md", "Biryani needs basmati rice, chicken, yoghurt and fried onions.")
        out = skills.run("search_my_documents", {"question": "what are the coffman conditions for deadlocks"})
        self.assertTrue(out.startswith("Passages from your files: [os lecture 5.txt"))
        self.assertIn("biryani", skills.run("search_my_documents", {"question": "biryani rice"}).lower())
        self.assertIn("2 documents", skills.run("list_documents"))

    def test_memories_are_searchable_but_not_in_incognito(self):
        skills.run("remember", {"fact": "my favourite subject is operating systems"})
        self.assertIn("my memories", skills.run("search_my_documents", {"question": "favourite subject"}))

    def test_learn_and_forget_a_document(self):
        import tempfile
        src = os.path.join(tempfile.mkdtemp(), "Notes Week 3.md")
        with open(src, "w", encoding="utf-8") as f:
            f.write("Normalisation removes redundancy: first, second and third normal form.")
        self.assertIn("I've read Notes Week 3.md", skills.run("learn_document", {"file": src}))
        self.assertTrue(os.path.exists(src))   # the original stays where it was
        self.assertIn("normal form", skills.run("search_my_documents", {"question": "normalisation"}))
        self.assertIn("Removed Notes Week 3.md", skills.run("forget_document", {"name": "week 3"}))
        self.assertTrue(os.path.exists(src))

    def test_reads_word_files(self):
        import zipfile
        path = os.path.join(self.k.folder(), "cv.docx")
        os.makedirs(self.k.folder(), exist_ok=True)
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("word/document.xml", "<w:document><w:body><w:p><w:r><w:t>Warda Rehman</w:t></w:r></w:p>"
                                            "<w:p><w:r><w:t>BS Computer Science</w:t></w:r></w:p></w:body></w:document>")
        self.assertEqual(self.k.read_text(path).split(), ["Warda", "Rehman", "BS", "Computer", "Science"])


class TestOfflineBrain(unittest.TestCase):
    """A fake Ollama stands in, so no model has to be installed."""

    def setUp(self):
        import local_brain
        self.lb = local_brain
        local_brain.reset()
        self.saved = (local_brain.models, local_brain._chat)
        local_brain.models = lambda: ["embeddinggemma:latest", "llama3.2:3b", "qwen3:1.7b"]

    def tearDown(self):
        self.lb.models, self.lb._chat = self.saved
        self.lb.reset()

    def test_picks_a_chat_model_not_an_embedding_model(self):
        self.assertEqual(self.lb.model(), "qwen3:1.7b")

    def test_offers_only_fitting_skills(self):
        names = [s.name for s in self.lb.pick_tools("find food near me")]
        self.assertIn("nearby_places", names)
        self.assertLessEqual(len(names), self.lb.TOOLS_PER_QUESTION)
        self.assertNotIn("empty_recycle_bin", names)

    def test_uses_a_skill_then_answers(self):
        replies = [("", [{"function": {"name": "flip_coin", "arguments": {}}}]), ("It's heads.", [])]
        seen_tools = []

        def fake_chat(messages, tools, on_text):
            seen_tools.append([t["function"]["name"] for t in tools])
            return replies.pop(0)
        self.lb._chat = fake_chat
        self.assertEqual(self.lb.ask("flip a coin"), "It's heads.")
        self.assertIn("flip_coin", seen_tools[0])
        self.assertEqual([m["role"] for m in self.lb._history], ["user", "assistant", "tool", "assistant"])

    def test_gemini_falls_back_to_the_offline_brain(self):
        import brain
        import urllib.error
        saved = (brain._request, dict(brain._state), os.environ.get("GEMINI_API_KEY"))
        os.environ["GEMINI_API_KEY"] = "test-key-not-real"
        brain._state.update(model="gemini-test", backups=[], search=False, think={}, cool={}, mode="auto")

        def offline(*a, **k):
            raise urllib.error.URLError("no internet")
            yield
        brain._request = offline
        self.lb._chat = lambda messages, tools, on_text: ("Offline answer.", [])
        try:
            self.assertEqual(brain.ask("hello"), "Offline answer.")
            brain._state["mode"] = "online"   # online only: no fallback
            self.assertIn("can't connect", brain.ask("hello"))
        finally:
            brain._request, state, key = saved
            brain._state.clear()
            brain._state.update(state)
            if key is None:
                os.environ.pop("GEMINI_API_KEY", None)
            else:
                os.environ["GEMINI_API_KEY"] = key
            brain.reset()


class TestAttentive(unittest.TestCase):
    """Round 7: Urdu yes/no, sound-alike contact names, following a plugged-in headset, re-asking."""

    def test_yes_and_no_in_english_and_urdu(self):
        import zen
        for yes in ["yes", "haan ji", "theek hai bhej do", "kar do na", "send this message to Warda", "ہاں"]:
            self.assertTrue(zen.is_yes(yes), yes)
        for no in ["no", "nahi", "don't send it", "why did you cancel", "", "maybe later", "not now"]:
            self.assertFalse(zen.is_yes(no), no)

    def test_contact_names_match_how_they_sound(self):
        contacts = {"warda": "+1", "zainab": "+2", "ali": "+3"}
        self.assertEqual(skills._contact_name("Vardha", contacts), "warda")
        self.assertEqual(skills._contact_name("Varsha", contacts), "warda")
        self.assertEqual(skills._contact_name("Zenab", contacts), "zainab")
        self.assertIsNone(skills._contact_name("Kumar Vishwas", contacts))

    def test_whatsapp_without_contacts_says_how_to_save_one(self):
        from unittest import mock
        with mock.patch.object(skills, "_load_json", return_value={}), \
                mock.patch.dict(os.environ, {"WHATSAPP_PHONE": ""}):
            self.assertIn("save contact", skills.send_whatsapp("hi", to="Warda"))

    def test_speaker_follows_windows(self):
        import audio_devices, voice
        from unittest import mock
        sp = voice.Speaker.__new__(voice.Speaker)
        old = mock.Mock()
        sp.out, sp.out_device = old, "headphones-out"
        with mock.patch.object(audio_devices, "speaker_id", return_value="usb-headset"), \
                mock.patch.object(voice, "_PcmOut", return_value="fresh"):
            sp._follow_speaker()
        self.assertEqual((sp.out, sp.out_device), ("fresh", "usb-headset"))
        old.device.close.assert_called_once()
        with mock.patch.object(audio_devices, "speaker_id", return_value="usb-headset"), \
                mock.patch.object(voice, "_PcmOut") as again:
            sp._follow_speaker()   # same device: nothing reopened
        again.assert_not_called()

    def test_microphone_follows_windows(self):
        import audio_devices, listener
        from unittest import mock
        lis = listener.Listener.__new__(listener.Listener)
        lis._device_checked, lis._mic_device = 0.0, "laptop-mic"
        with mock.patch.object(audio_devices, "microphone_id", return_value="usb-mic"), \
                mock.patch.object(lis, "_reopen_mic") as reopen:
            lis._follow_microphone()
            reopen.assert_called_once_with(switch=True)
            lis._follow_microphone()   # checked moments ago: not again yet
            reopen.assert_called_once()

    def test_unclear_speech_is_asked_again(self):
        import zen
        from unittest import mock
        z = zen.Zen.__new__(zen.Zen)
        z.listener = mock.Mock(unclear=True)
        z.listener.hear.side_effect = ["", "what time is it"]
        z.emit = mock.Mock()
        z.say, z.done_speaking = mock.Mock(), mock.Mock()
        self.assertEqual(z._hear(), "what time is it")
        z.say.assert_called_once()
        self.assertIn("didn't catch", z.say.call_args[0][0])


class TestSecurity(unittest.TestCase):
    """Round 8: a web page can't drive Zen through the bridge, outside text can't make the AI act, and
    secrets never go to the AI."""

    def test_bridge_hangs_up_on_a_web_page(self):
        import socket as so
        import bridge
        b = bridge.Bridge(port=0)
        b.start_background = None   # not needed: drive the read loop directly
        a, c = so.socketpair()
        import threading
        t = threading.Thread(target=b._read_loop, args=(a,), daemon=True)
        t.start()
        # what a browser sends for fetch("http://127.0.0.1:47800", {method: "POST", body: ...})
        c.sendall(b"POST / HTTP/1.1\r\nHost: 127.0.0.1:47800\r\nContent-Type: text/plain\r\n\r\n"
                  b'{"type": "command", "text": "shut down the computer"}\n')
        t.join(2)
        self.assertFalse(t.is_alive(), "the bridge should hang up")
        self.assertTrue(b.inbox.empty(), "the hidden command must not reach Zen")
        b.server.close()

    def test_bridge_still_takes_zen_window_messages(self):
        import bridge
        b = bridge.Bridge(port=0)
        self.assertIsNot(b.handle(b'{"type": "command", "text": "what time is it"}'), False)
        self.assertEqual(b.inbox.get_nowait(), "what time is it")
        self.assertIs(b.handle(b"GET / HTTP/1.1"), False)
        self.assertIs(b.handle(b"[1, 2]"), False)
        b.server.close()

    def test_programs_are_never_opened(self):
        for path in [r"C:\x\evil.exe", r"C:\x\evil.exe.", r"C:\x\evil.exe . ", r"C:\x\a.lnk", r"C:\x\a.hta",
                     r"C:\x\run.py", r"C:\x\notes.txt:evil.exe", r"C:\x\SETUP.MSI"]:
            self.assertTrue(skills._runs_code(path), path)
        for path in [r"C:\x\report.pdf", r"C:\x\photo.jpg", r"C:\x\folder"]:
            self.assertFalse(skills._runs_code(path), path)

    def test_ai_must_ask_before_acting_after_reading_the_web(self):
        from unittest import mock
        ran = []
        with mock.patch.object(skills, "run", side_effect=lambda n, a=None: ran.append(n) or "done"), \
                mock.patch.object(skills, "confirm", return_value=False) as ask:
            skills.new_ai_turn()
            skills.run_for_ai("type_text", {"text": "hi"})          # nothing read yet: no question
            self.assertEqual(ask.call_count, 0)
            skills.run_for_ai("web_search", {"query": "news"})
            result = skills.run_for_ai("type_text", {"text": "rm -rf"})   # a page may have asked for this
            self.assertEqual(ask.call_count, 1)
            self.assertIn("didn't", result)
            self.assertEqual(ran, ["type_text", "web_search"])
            skills.new_ai_turn()                                    # a new question starts clean
            skills.run_for_ai("type_text", {"text": "hi"})
            self.assertEqual(ask.call_count, 1)

    def test_secrets_stay_off_the_clipboard_reader(self):
        self.assertTrue(skills._looks_secret("AIza" + "b" * 35))
        self.assertTrue(skills._looks_secret("Hunter2Pass!"))
        self.assertFalse(skills._looks_secret("meeting at 5 with Ali"))
        self.assertTrue(skills._SECRET_TITLE.search(".env - jarvis - Visual Studio Code"))
        self.assertFalse(skills._SECRET_TITLE.search("Gmail - Inbox"))

    def test_screen_is_not_sent_while_secrets_are_open(self):
        from unittest import mock
        with mock.patch.object(skills, "_secret_window", return_value=".env - jarvis"):
            self.assertIn("won't look", skills.look_at_screen())



class TestUrduOnScreen(unittest.TestCase):
    """Round 9: Urdu shows as joined letters, right to left; "what is the weather" isn't a city."""

    def test_urdu_letters_are_joined_and_right_to_left(self):
        import urdu_text
        shown = urdu_text.for_screen("اس میں")
        self.assertNotEqual(shown, "اس میں")
        self.assertTrue(all(0xFB50 <= ord(c) <= 0xFEFC or c == " " for c in shown), shown)   # connected shapes
        self.assertEqual(shown.split(" ")[-1], urdu_text.for_screen("اس"))   # first word drawn on the right
        self.assertEqual(urdu_text.for_screen("hello Warda"), "hello Warda")   # English untouched

    def test_long_urdu_is_wrapped_in_reading_order(self):
        import urdu_text
        text = " ".join(["پاکستان"] * 30)
        lines = urdu_text.for_screen(text).split("\n")
        self.assertGreater(len(lines), 1)
        self.assertTrue(all(len(line) <= urdu_text.LINE for line in lines))

    def test_bridge_marks_urdu_right_to_left(self):
        import bridge
        b = bridge.Bridge(port=0)
        sent = []
        b.clients = [type("C", (), {"sendall": lambda self, line: sent.append(json.loads(line))})()]
        b.send("zen", "آج موسم صاف ہے")
        b.send("zen", "It's sunny.")
        self.assertTrue(sent[0]["rtl"])
        self.assertNotIn("rtl", sent[1])
        b.server.close()

    def test_weather_questions_are_not_cities(self):
        for said in ["what is the weather", "how is the weather", "whats the weather", "today weather"]:
            self.assertEqual(router.route(said).args, {}, said)
        self.assertEqual(router.route("karachi weather").args, {"city": "karachi"})
        self.assertEqual(router.route("what is the weather in lahore").args, {"city": "lahore"})


class TestFarAwayGuess(unittest.TestCase):
    """A name cut off by the microphone ("how far is Dol") mustn't become a route to France."""

    def setUp(self):
        from unittest import mock
        import places
        self.places = places
        places._last_places.clear()
        places._last_target.clear()
        starts = mock.patch.object(places, "_starts_nearby", return_value=None)   # no network in tests
        self.starts = starts.start()
        self.addCleanup(starts.stop)

    def test_half_a_name_finds_the_place_near_you(self):
        from unittest import mock
        france = [{"name": "Dol", "display_name": "Dol, Zagreb County, Croatia", "addresstype": "village",
                   "importance": 0.44, "lat": "45.69", "lon": "15.52"}]
        self.starts.return_value = ("Dolmen Mall", 24.876, 67.063)
        with mock.patch.object(self.places, "_nominatim", side_effect=self._search([], france)):
            self.assertEqual(self.places._resolve("Dol", (24.86, 67.0))[0], "Dolmen Mall")

    def test_a_big_city_beats_a_shop_named_after_it(self):
        from unittest import mock
        hotel = [{"name": "Lahore Data Hotel", "lat": "24.88", "lon": "67.14"}]
        city = [{"name": "Lahore", "addresstype": "city", "importance": 0.66, "lat": "31.56", "lon": "74.31"}]
        with mock.patch.object(self.places, "_nominatim", side_effect=self._search(hotel, city)):
            self.assertEqual(self.places._resolve("lahore", (24.86, 67.0))[0], "Lahore")

    def _search(self, local, world):
        return lambda path, **p: (local if p.get("bounded") else world)

    def test_half_a_name_far_away_asks_again(self):
        from unittest import mock
        france = [{"name": "Dol-de-Bretagne", "display_name": "Dol-de-Bretagne, Ille-et-Vilaine, France",
                   "lat": "48.55", "lon": "-1.75"}]
        with mock.patch.object(self.places, "_nominatim", side_effect=self._search([], france)):
            with self.assertRaises(LookupError) as e:
                self.places._resolve("Dol", (24.86, 67.0))
        self.assertIn("full name", str(e.exception))

    def test_a_far_city_named_exactly_is_fine(self):
        from unittest import mock
        lahore = [{"name": "Lahore", "display_name": "Lahore, Punjab, Pakistan", "lat": "31.52", "lon": "74.36"}]
        with mock.patch.object(self.places, "_nominatim", side_effect=self._search([], lahore)):
            self.assertEqual(self.places._resolve("lahore", (24.86, 67.0))[0], "Lahore")

    def test_nearby_matches_still_win(self):
        from unittest import mock
        near = [{"name": "Dolmen Mall Clifton", "lat": "24.80", "lon": "67.03"}]
        with mock.patch.object(self.places, "_nominatim", side_effect=self._search(near, [])):
            self.assertEqual(self.places._resolve("dolmen mall", (24.86, 67.0))[0], "Dolmen Mall Clifton")


class TestRound10(unittest.TestCase):
    """Bugs from the full screenshot run: focus sessions with a length, English-first Urdu lines."""

    def test_focus_session_with_a_length_is_not_an_app(self):
        cases = {
            "start a 25 minute focus session on operating systems": {"minutes": "25", "task": "operating systems"},
            "start focus on physics for 30 minutes": {"task": "physics", "minutes": "30"},
            "start a 45-minute study session": {"minutes": "45"},
        }
        for said, args in cases.items():
            r = router.route(said)
            self.assertEqual((r.skill, r.args), ("start_focus", args), said)
        self.assertEqual(router.route("start chrome").skill, "open_anything")

    def test_a_line_starting_in_english_reads_from_the_left(self):
        import urdu_text
        shown = urdu_text.for_screen("In Urdu: صبح بخیر")
        self.assertTrue(shown.startswith("In Urdu:"), shown)
        self.assertTrue(urdu_text.for_screen("صبح بخیر، Warda").startswith("Warda"))


class TestQuietFollowUp(unittest.TestCase):
    """Unclear sound while just waiting for a follow-up is someone else in the room: no "say it again"."""

    def test_follow_up_window_does_not_re_ask(self):
        import zen
        from unittest import mock
        z = zen.Zen.__new__(zen.Zen)
        z.listener = mock.Mock(unclear=True)
        z.listener.hear.return_value = ""
        z.emit, z.say, z.done_speaking = mock.Mock(), mock.Mock(), mock.Mock()
        self.assertEqual(z._hear(ask_again=False), "")
        z.say.assert_not_called()
        self.assertEqual(z.listener.hear.call_count, 1)

    def test_threshold_does_not_drift_to_zero(self):
        import listener
        self.assertGreaterEqual(listener.MIN_ENERGY, 50)
        src = open(listener.__file__, encoding="utf-8").read()
        self.assertIn("dynamic_energy_threshold = False", src)
