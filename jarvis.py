"""Jarvis: a Python voice assistant for Windows, with Claude as its brain.

    python jarvis.py           talk to Jarvis
    python jarvis.py --text    type to Jarvis instead (no microphone needed)
    python jarvis.py --mute    don't speak replies out loud, only print them

Common commands are matched instantly by router.py (free, works offline).
Everything else goes to Claude (brain.py), which can use all of Jarvis's skills.
"""

import argparse
import datetime
import os
import sys

# Load API keys and settings from .env (never commit that file).
try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))
except ImportError:
    pass  # python-dotenv is optional; environment variables also work

import router
import skills

try:
    import brain
except ModuleNotFoundError:  # the anthropic package isn't installed
    brain = None

EXIT_WORDS = {"exit", "close", "goodbye", "good bye", "quit", "bye", "stop", "you can sleep",
              "ok goodbye", "okay goodbye", "go to sleep", "bye jarvis", "goodbye jarvis"}
YES_WORDS = ("yes", "yeah", "yep", "yup", "sure", "ok", "okay", "do it", "go ahead", "confirm")


class Jarvis:
    def __init__(self, text_mode=False, mute=False):
        self.text_mode = text_mode
        self.engine = None
        self.recognizer = None
        if not mute:
            try:
                import pyttsx3
                self.engine = pyttsx3.init("sapi5")
                voices = self.engine.getProperty("voices")
                if voices:
                    self.engine.setProperty("voice", voices[0].id)
                self.engine.setProperty("rate", 185)
            except Exception as e:
                print(f"(Voice output is off: {e})")
        if not text_mode:
            try:
                import speech_recognition as sr
                self.recognizer = sr.Recognizer()
                self.recognizer.pause_threshold = 1
                sr.Microphone()  # fails here if PyAudio or the microphone is missing
            except Exception as e:
                print(f"(Microphone unavailable: {e}. Switching to typing mode.)")
                self.text_mode = True
        skills.confirm = self.confirm  # risky skills ask before running

    # ---- speech out / in ------------------------------------------------
    def speak(self, text):
        print(f"Jarvis: {text}")
        if self.engine:
            self.engine.say(text)
            self.engine.runAndWait()

    def listen(self):
        """Return what the user said or typed, or "" if nothing was understood."""
        if self.text_mode:
            try:
                return input("You: ").replace("﻿", "").strip()  # drop a byte-order mark from piped input
            except EOFError:
                return "exit"
        import speech_recognition as sr
        with sr.Microphone() as source:
            print("listening...")
            try:
                audio = self.recognizer.listen(source, timeout=5, phrase_time_limit=10)
            except sr.WaitTimeoutError:
                return ""
        try:
            print("recognizing...")
            text = self.recognizer.recognize_google(audio, language="en-in")
            print(f"You: {text}")
            return text
        except sr.UnknownValueError:
            return ""
        except sr.RequestError:
            self.speak("I can't reach the speech recognition service. Please check the internet.")
            return ""

    def ask_user(self, question):
        self.speak(question)
        answer = self.listen()
        if not answer:  # one retry
            self.speak("Sorry, I didn't catch that. " + question)
            answer = self.listen()
        return answer

    def confirm(self, question):
        words = self.ask_user(question + " Please say yes or no.").lower().replace(",", " ").split()
        said = " ".join(words)
        return "no" not in words and any(w in words or said.startswith(w) for w in YES_WORDS)

    # ---- main loop ------------------------------------------------------
    def greet(self):
        now = datetime.datetime.now()
        part = "morning" if now.hour < 12 else "afternoon" if now.hour < 18 else "evening"
        self.speak(f"Good {part}, Warda! It's {now:%I:%M %p}.".replace(" 0", " "))
        self.speak("I'm Jarvis. What can I do for you?")

    def handle(self, query):
        """Act on one command. Returns False when it's time to stop."""
        text = query.lower().strip().rstrip(".!")
        if text in EXIT_WORDS:
            self.speak("Goodbye Warda, have a great day!")
            return False
        if "new conversation" in text or "forget our conversation" in text or text == "start over":
            if brain:
                brain.reset()
            self.speak("Okay, I've started a fresh conversation.")
            return True
        if text in ("chat with me", "let's chat", "talk to me"):
            query = self.ask_user("Sure! What would you like to talk about?")
            if query:
                self.speak(self.think(query))
            return True

        command = router.route(text)
        if command is None:
            self.speak(self.think(query))
            return True
        for param, question in command.ask.items():
            answer = self.ask_user(question)
            if not answer:
                self.speak("Sorry, I didn't catch that. Let's try again later.")
                return True
            command.args[param] = answer
        print(f"  [{command.skill} {command.args or ''}]")
        self.speak(router.execute(command))
        return True

    def think(self, query):
        if brain is None:
            return "My brain isn't installed yet. Please run pip install anthropic."
        return brain.ask(query, on_tool=lambda name, args: print(f"  [Claude is using {name} {args or ''}]"))

    def run(self):
        self.greet()
        while True:
            while not skills.announcements.empty():  # timers and reminders that went off
                self.speak(skills.announcements.get())
            query = self.listen()
            if not query:
                continue
            try:
                if not self.handle(query):
                    break
            except Exception as e:  # keep Jarvis alive whatever happens
                import traceback
                traceback.print_exc()
                self.speak(f"Sorry, something went wrong: {e}")


def main():
    parser = argparse.ArgumentParser(description="Jarvis voice assistant")
    parser.add_argument("--text", action="store_true", help="type instead of speaking")
    parser.add_argument("--mute", action="store_true", help="print replies without speaking them")
    args = parser.parse_args()
    try:
        Jarvis(text_mode=args.text, mute=args.mute).run()
    except KeyboardInterrupt:
        print("\nGoodbye!")
        sys.exit(0)


if __name__ == "__main__":
    main()
 