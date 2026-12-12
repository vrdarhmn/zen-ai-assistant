"""Zen's ears: an always-open microphone, a "Hey Zen" wake word, and speech to text.

Two ways to hear "Hey Zen":

* Offline (best): put a custom openWakeWord model at models/hey_zen.onnx
  (see README, "Train the wake word"). It runs on the laptop, so nothing
  leaves the computer until you say the wake word, and it can interrupt Zen.
* Name spotting (works straight away): Zen transcribes what it hears with
  speech recognition and wakes when a phrase contains "Zen".
"""

import os
import re

HERE = os.path.dirname(os.path.abspath(__file__))
RATE = 16000          # what the wake-word model expects
FRAME = 1280          # 80 ms of audio per wake-word check
WAKE_MODEL = os.getenv("ZEN_WAKE_MODEL", os.path.join(HERE, "models", "hey_zen.onnx"))
WAKE_THRESHOLD = float(os.getenv("ZEN_WAKE_THRESHOLD", "0.5"))
LANGUAGE = os.getenv("ZEN_LANGUAGE", "en-IN")
# How speech recognition tends to write the name: "Zen", "Xen", "Zenn".
NAME = re.compile(r"\b(?:(?:hey|hi|ok|okay)\s+)?(?:zen|xen|zenn)\b[\s,.]*", re.I)


class Listener:
    def __init__(self, use_wake_word=True):
        import speech_recognition as sr
        self.sr = sr
        self.recognizer = sr.Recognizer()
        self.recognizer.pause_threshold = 0.7        # stop listening sooner after you finish
        self.recognizer.non_speaking_duration = 0.4
        self.recognizer.dynamic_energy_threshold = True
        self.mic = sr.Microphone(sample_rate=RATE, chunk_size=FRAME)
        self.mic.__enter__()  # keep the microphone open: no start-up delay per command
        print("(Calibrating the microphone, please stay quiet for a second...)")
        self.recognizer.adjust_for_ambient_noise(self.mic, duration=0.8)
        self.wake_model = self._load_wake_model() if use_wake_word else None
        self.wake_word = use_wake_word

    @staticmethod
    def _load_wake_model():
        if not os.path.exists(WAKE_MODEL):
            print("(No offline wake-word model yet, so I'll listen for my name with speech recognition.)")
            return None
        try:
            from openwakeword.model import Model
            return Model(wakeword_models=[WAKE_MODEL], inference_framework="onnx")
        except Exception as e:
            print(f"(Offline wake word unavailable ({type(e).__name__}); I'll listen for my name instead.)")
            return None

    # ---- wake word ------------------------------------------------------------
    def heard_wake_word(self):
        """Read ~80 ms of audio; True if it contained "hey Zen". Needs the offline model."""
        if not self.wake_model:
            return False
        import numpy as np
        audio = np.frombuffer(self.mic.stream.read(FRAME), dtype=np.int16)
        scores = self.wake_model.predict(audio)
        if max(scores.values(), default=0) >= WAKE_THRESHOLD:
            self.wake_model.reset()
            return True
        return False

    def wait_for_wake_word(self, poll=None):
        """Block until the wake word is heard. poll() returning text (e.g. typed in the HUD) wins.

        Returns "" when woken by voice, or the polled text.
        """
        if self.wake_model:
            while True:
                if poll:
                    typed = poll()
                    if typed:
                        return typed
                if self.heard_wake_word():
                    return ""
        # Name spotting: listen to phrases and wake on one that contains "Zen".
        while True:
            if poll:
                typed = poll()
                if typed:
                    return typed
            said = self.hear(timeout=3, limit=8)
            rest = after_name(said)
            if rest is not None:
                return rest  # "" if they only said "Hey Zen"

    # ---- speech to text ---------------------------------------------------------
    def hear(self, timeout=6, limit=12):
        """Listen for one phrase and return it as text ("" if nothing understood)."""
        sr = self.sr
        try:
            audio = self.recognizer.listen(self.mic, timeout=timeout, phrase_time_limit=limit)
        except sr.WaitTimeoutError:
            return ""
        try:
            return self.recognizer.recognize_google(audio, language=LANGUAGE)
        except sr.UnknownValueError:
            return ""
        except sr.RequestError:
            print("(speech recognition service unreachable)")
            return ""


def after_name(said):
    """If `said` contains the wake name, return what came after it ("" if nothing); else None.

    "hey zen what's the time" -> "what's the time";  "a dozen eggs" -> None
    """
    m = NAME.search(said or "")
    return said[m.end():].strip() if m else None
