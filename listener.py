"""Jarvis's ears: an always-open microphone, a "Hey Jarvis" wake word, and speech to text.

The wake word runs offline on the laptop with openWakeWord's pretrained
"hey jarvis" model, so nothing leaves the computer until you say it. Without
openWakeWord installed, Jarvis listens for its name in what you say instead.
"""

import os

RATE = 16000          # what the wake-word model expects
FRAME = 1280          # 80 ms of audio per wake-word check
WAKE_THRESHOLD = float(os.getenv("JARVIS_WAKE_THRESHOLD", "0.5"))
LANGUAGE = os.getenv("JARVIS_LANGUAGE", "en-IN")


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
        try:
            import openwakeword
            from openwakeword.model import Model
            try:
                return Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
            except Exception:
                openwakeword.utils.download_models(["hey_jarvis"])  # first run only
                return Model(wakeword_models=["hey_jarvis"], inference_framework="onnx")
        except Exception as e:
            print(f"(Offline wake word unavailable ({type(e).__name__}); I'll listen for my name instead.)")
            return None

    # ---- wake word ------------------------------------------------------------
    def heard_wake_word(self):
        """Read ~80 ms of audio; True if it contained "hey Jarvis". Needs the offline model."""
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
        # Fallback: listen to phrases and wake when one starts with "jarvis".
        while True:
            if poll:
                typed = poll()
                if typed:
                    return typed
            said = self.hear(timeout=3, limit=8).lower()
            if "jarvis" in said:
                rest = said.split("jarvis", 1)[1].strip(" ,.")
                return rest or ""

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
