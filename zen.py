"""Zen: a Python voice assistant for Windows, with Google Gemini (free tier) as its brain.

    python zen.py              desktop HUD with voice ("Hey Zen")
    python zen.py --console    in the terminal, no window
    python zen.py --text       type instead of talking (no microphone needed)
    python zen.py --mute       don't speak replies out loud
    python zen.py --no-wake    answer every phrase, no "Hey Zen" needed

Say "Hey Zen", then your command. Right after Zen answers you can ask a
follow-up without the wake word. Say "Hey Zen" while it's talking (or press
any key in the terminal) to interrupt it.

Common commands are matched instantly by router.py (free, works offline).
Everything else goes to Gemini (brain.py), which can use all of Zen's skills.
"""

import argparse
import datetime
import os
import queue
import re
import sys
import threading
import time

# Load API keys and settings from .env (never commit that file).
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass  # python-dotenv is optional; environment variables also work

import life
import router
import skills
from voice import SentenceSplitter, Speaker

brain = None  # loaded in the background at start-up (importing the SDK takes a moment)

EXIT_WORDS = {"exit", "goodbye", "good bye", "quit", "bye", "you can sleep", "ok goodbye", "okay goodbye",
              "go to sleep", "bye zen", "goodbye zen", "shut down zen", "exit zen"}
LISTEN = "\x00listen"   # sent by the frontend's mic button: listen now, no wake word needed
YES_WORDS = ("yes", "yeah", "yep", "yup", "yes please", "sure", "ok", "okay", "do it", "go ahead", "confirm",
             "of course", "absolutely", "correct", "right", "please do", "send it", "send", "go for it",
             # Urdu / Roman Urdu
             "haan", "han", "haa", "haanji", "haan ji", "ji", "jee", "g", "theek hai", "thik hai", "theek", "bilkul",
             "bhej do", "bhejo", "bhej", "kar do", "karo", "ہاں", "جی", "ٹھیک ہے", "بھیج دو")
NO_WORDS = ("no", "nope", "nah", "don't", "do not", "dont", "cancel", "stop", "wait", "not now", "never mind",
            "nahi", "nahin", "nai", "mat", "mat karo", "rehne do", "نہیں", "مت")


def _says(text, words):
    return any(re.search(r"(?<!\w)" + re.escape(w) + r"(?!\w)", text) for w in words)


def is_yes(answer):
    """A yes to a yes/no question, in English or Urdu. "No" anywhere wins: nothing risky on a maybe."""
    text = " ".join(str(answer).lower().replace(",", " ").replace(".", " ").split())
    return bool(text) and not _says(text, NO_WORDS) and _says(text, YES_WORDS)


def _load_brain():
    global brain
    try:
        import brain as b
        b.warm_up()
        brain = b
    except Exception as e:  # no internet at start-up: the brain still loads, and retries on the first question
        print(f"[Zen] brain warm-up: {e}")
        import brain as b
        brain = b


def _chime():
    try:
        import winsound
        winsound.Beep(1046, 70)
    except Exception:
        pass


class Zen:
    def __init__(self, text_mode=False, mute=False, wake_word=True, ui=None, inbox=None):
        self.text_mode = text_mode
        self.ui = ui                       # callback(kind, data) for the HUD
        self.inbox = inbox or queue.Queue()  # commands typed into the HUD
        self.stop_requested = threading.Event()
        self.follow_up = False             # listen once without the wake word
        self.interrupted = False           # user cut Zen off with the wake word
        self.voice = None if mute else Speaker()
        if self.voice:
            self.voice.on_speaking = lambda on: self.emit("state", "speaking" if on else "idle")
        self.listener = None
        if not text_mode:
            try:
                from listener import Listener
                self.listener = Listener(use_wake_word=wake_word)
                self.listener.on_mic_problem = self._mic_problem
                self.listener.zen_speaking = lambda: bool(self.voice and self.voice.busy())
            except Exception as e:
                print(f"(Microphone unavailable: {e}. Switching to typing mode.)")
                self.text_mode = True
        skills.confirm = self.confirm  # risky skills ask before running
        self._brain_thread = None

    def learn_voice(self):
        """'Learn my voice': record the user saying "Hey Zen" three times and accept the way their
        "Zen" sounds to the offline wake word from now on."""
        import json
        import listener as ears
        spotter = self.listener and self.listener.spotter
        if not spotter:
            self.say("I can only learn your voice when the microphone and my offline wake word are on.")
            return
        recordings = []
        for attempt in range(3):
            self.say("Say: Hey Zen." if attempt == 0 else "Again, please: Hey Zen.")
            self.done_speaking()
            time.sleep(0.25)          # let the room go quiet after my voice
            _chime()
            self.emit("state", "listening")
            frames = int(3.0 * ears.RATE / ears.FRAME)
            recordings.append(b"".join(self.listener.mic.stream.read(ears.FRAME) for _ in range(frames)))
            self.emit("state", "idle")
        clear, heard_as = ears.learn_from_recordings(spotter.model, recordings)
        new = {w for w in heard_as if heard_as.count(w) >= 2 or (clear == 0 and w)}
        if new:
            spotter.learned |= new
            path = ears.learned_path()
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                json.dump(sorted(spotter.learned), f)
        if clear == 3:
            self.say("I heard you clearly all three times. Just say Hey Zen whenever you need me.")
        elif new:
            self.say(f"Got it. Your Zen sounds like '{', '.join(sorted(new))}' to my ears, so I'll answer to "
                     f"that too after 'hey'. Try it: say Hey Zen.")
        elif clear:
            self.say(f"I heard you {clear} of 3 times. Speak a little closer to the laptop and I'll catch it.")
        else:
            self.say("I couldn't hear you at all. Check that the microphone isn't muted, then say 'learn my "
                     "voice' again. You can always type to me or press the mic button.")

    def _mic_problem(self, message, quiet=False):
        self.emit("notify", message)
        if not quiet:
            self.say(message)

    def emit(self, kind, data=None):
        if self.ui:
            self.ui(kind, data)

    # ---- speaking -------------------------------------------------------------
    def say(self, text):
        """Queue `text` to be spoken (returns immediately)."""
        text = str(text)
        print(f"Zen: {text}")
        life.trace_reply(text)
        # the words appear on screen when Zen starts saying them, not seconds before
        if not (self.voice and self.voice.say(text, on_start=lambda: self.emit("zen", text))):
            self.emit("zen", text)

    def done_speaking(self):
        if self.voice:
            self.voice.wait(interrupted=self._interrupt_requested)

    def _interrupt_requested(self):
        if self.stop_requested.is_set():
            self.stop_requested.clear()
            return True
        if not self.inbox.empty():  # a typed command cuts in
            return True
        if not self.ui:
            try:
                import msvcrt
                if msvcrt.kbhit():
                    while msvcrt.kbhit():
                        msvcrt.getwch()
                    return True
            except ImportError:
                pass
        if self.listener and self.listener.offline_wake and self.listener.heard_wake_word():
            self.interrupted = True
            return True
        return False

    def _announce(self):
        """Speak timers and reminders that went off."""
        while not skills.announcements.empty():
            message = skills.announcements.get()
            self.emit("notify", message)
            self.say(message)
            self.done_speaking()

    # ---- listening --------------------------------------------------------------
    def _typed(self):
        if not self.ui:
            try:
                return input("You: ").replace("\ufeff", "").strip()  # drop a byte-order mark from piped input
            except EOFError:
                return "exit"
        while True:
            try:
                return self.inbox.get(timeout=0.2).strip()
            except queue.Empty:
                self._announce()

    def _poll(self):
        self._announce()
        try:
            return self.inbox.get_nowait().strip()
        except queue.Empty:
            return ""

    def _hear(self, timeout=8, ask_again=True):
        """Listen for one phrase. Heard speech but couldn't make out the words? Say so and listen
        once more, instead of silently going back to sleep. Not while just waiting for a possible
        follow-up (ask_again=False): there, unclear sound is usually someone else in the room."""
        for attempt in range(1 + ask_again):
            self.emit("state", "listening")
            text = self.listener.hear(timeout=timeout)
            self.emit("state", "idle")
            if text:
                print(f"You: {text}")
                return text
            if attempt or not ask_again or not getattr(self.listener, "unclear", False):
                return ""
            self.say("Sorry, I didn't catch that. Could you say it again?")
            self.done_speaking()
        return ""

    def next_command(self):
        """Wait for the next command: typed, a follow-up, "Hey Zen" + speech, or the mic button."""
        text = self._wait_for_command()
        return self._listen_now() if text == LISTEN else text

    def _listen_now(self):
        """Push-to-talk: listen straight away, without the wake word."""
        if not self.listener:
            self.say("My microphone is off in typing mode.")
            return ""
        if self.voice:
            self.voice.stop()
        _chime()
        return self._hear()

    def _wait_for_command(self):
        self.done_speaking()
        self._announce()
        if self.text_mode:
            self.emit("state", "idle")
            return self._typed()
        typed = self._poll()
        if typed:
            return typed
        if self.interrupted or self.follow_up or not self.listener.wake_word:
            quick = self.follow_up and not self.interrupted
            self.interrupted = self.follow_up = False
            text = self._hear(timeout=6 if quick else 8, ask_again=False)
            if text or not self.listener.wake_word:
                return text
        self.emit("state", "sleeping")
        woke = self.listener.wait_for_wake_word(poll=self._poll)
        if woke:  # typed in the HUD, or said "Zen, <command>" in one go
            return woke
        _chime()
        return self._hear()

    def ask_user(self, question):
        """Ask a question and return the answer ("" if none)."""
        for attempt in range(2):
            self.say(question if attempt == 0 else "Sorry, I didn't catch that. " + question)
            self.done_speaking()
            answer = self._typed() if self.text_mode else (self._poll() or self._hear())
            if answer == LISTEN:
                answer = self._listen_now()
            if answer:
                self.emit("you", answer)
                return answer
        return ""

    def confirm(self, question):
        return is_yes(self.ask_user(question + " Please say yes or no."))

    # ---- acting -------------------------------------------------------------------
    def greet(self):
        now = datetime.datetime.now()
        part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
        self.say(f"Good {part}, Warda! It's {now:%I:%M %p}.".replace(" 0", " "))
        if self.listener and self.listener.wake_word:
            self.say("Just call my name whenever you need me.")
        else:
            self.say("What can I do for you?")

    def handle(self, query):
        """Act on one command. Returns False when it's time to stop."""
        text = query.lower().strip().rstrip(".!")
        if text in EXIT_WORDS:
            self.say("Goodbye Warda, have a great day!")
            self.done_speaking()
            return False
        if text in ("stop", "cancel", "never mind", "nevermind", "shut up", "be quiet"):
            if self.voice:
                self.voice.stop()
            return True
        if "new conversation" in text or "forget our conversation" in text or text == "start over":
            if brain:
                brain.reset()
            self.say("Okay, I've started a fresh conversation.")
            return True

        pending = life.answer_pending(text)   # "yes" / "no" to a question Zen asked on its own
        if pending:
            life.trace_begin(query, "instant")
            self.say(pending)
            return True

        if re.search(r"\b(?:learn|train|recogni[sz]e|remember) my voice\b|\btrain (?:the |your )?wake ?word\b", text):
            life.trace_begin(query, "instant")
            self.learn_voice()
            return True

        both = router.split_commands(query)   # "set a timer for 10 minutes and add milk to my tasks"
        if both:
            for part in both:
                self.handle(part)
            return True

        command = router.route(query)
        life.trace_begin(query, "brain" if command is None else "instant")
        if command is None:
            self.think(query)
            return True
        for param, question in command.ask.items():
            answer = self.ask_user(question)
            if not answer:
                self.say("Okay, let's try that again later.")
                return True
            command.args[param] = answer
        print(f"  [{command.skill} {command.args or ''}]")
        self.emit("tool", command.skill)
        self.emit("state", "thinking")
        reply = router.execute(command)
        self.say(reply)
        if brain:   # so a later question to the brain can refer back to this
            brain.note_exchange(query, reply)
        return True

    def think(self, query):
        """Ask Gemini, speaking each sentence the moment it arrives."""
        self.emit("state", "thinking")
        if brain is None and self._brain_thread:
            self._brain_thread.join()
        if brain is None:
            self.say("My brain couldn't start. Please restart me.")
            return
        splitter, spoke = SentenceSplitter(), [False]

        def speak_sentences(sentences):
            for sentence in sentences:
                self.say(sentence)
                spoke[0] = True

        def on_tool(name, args):
            speak_sentences(splitter.flush())  # finish anything said before the tool call
            print(f"  [Gemini is using {name} {args or ''}]")
            self.emit("tool", name)
            self.emit("state", "thinking")

        reply = brain.ask(query, on_tool=on_tool, on_text=lambda chunk: speak_sentences(splitter.feed(chunk)))
        speak_sentences(splitter.flush())
        if not spoke[0]:  # errors come back without streaming
            self.say(reply)

    def run(self):
        self._brain_thread = threading.Thread(target=_load_brain, daemon=True)
        self._brain_thread.start()
        missed = skills.restore_reminders()
        life.start()  # time capsules, prediction check-ins, anniversaries
        if missed:
            print(f"({missed} reminder(s) went off while Zen was closed)")
        self.greet()
        while True:
            query = self.next_command()
            if not query:
                continue
            self.emit("you", query)
            started = time.perf_counter()
            try:
                for line in life.capsules_opened_by(query):  # a time capsule opens the moment you say it
                    self.emit("notify", line)
                    self.say(line)
                if not self.handle(query):
                    break
                for line in life.after_user_said(query):  # capsules that open, people to ask about
                    if line.startswith("A time capsule"):
                        self.emit("notify", line)
                    self.say(line)
            except Exception as e:  # keep Zen alive whatever happens
                import traceback
                traceback.print_exc()
                self.say(f"Sorry, something went wrong: {e}")
            if os.getenv("ZEN_TIMING"):
                print(f"  ({time.perf_counter() - started:.2f}s)")
            self.follow_up = bool(self.listener) and not self.text_mode
        self.emit("quit")


def main():
    parser = argparse.ArgumentParser(description="Zen voice assistant")
    parser.add_argument("--console", action="store_true", help="run in the terminal without the HUD window")
    parser.add_argument("--text", action="store_true", help="type instead of speaking")
    parser.add_argument("--mute", action="store_true", help="print replies without speaking them")
    parser.add_argument("--no-wake", action="store_true", help="no 'Hey Zen' needed")
    parser.add_argument("--classic", action="store_true", help="use the simple built-in HUD, not the Unity one")
    parser.add_argument("--core", action="store_true",
                        help="run only Zen's core for the Unity frontend (e.g. while it runs in the Unity Editor)")
    args = parser.parse_args()
    options = dict(text_mode=args.text, mute=args.mute, wake_word=not args.no_wake)
    if args.core or (not args.console and not args.classic):
        import bridge
        if args.core or os.path.exists(bridge.UNITY_APP):
            bridge.run(open_app=not args.core, **options)
            return
    if not args.console:
        try:
            import hud
            hud.run(**options)
            return
        except ImportError as e:
            print(f"(HUD unavailable: {e}; running in the terminal.)")
    try:
        Zen(**options).run()
    except KeyboardInterrupt:
        print("\nGoodbye!")
        sys.exit(0)


if __name__ == "__main__":
    main()
