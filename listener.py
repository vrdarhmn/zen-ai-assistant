"""Zen's ears: an always-open microphone, a "Hey Zen" wake word, and speech to text.

Three ways to hear "Hey Zen", best first:

* Custom model: put an openWakeWord model at models/hey_zen.onnx
  (see README, "Train your own wake word").
* Offline name spotter (the default): a small Vosk speech model on the laptop
  listens only for "Zen". Nothing leaves the computer until you say it, and it
  can interrupt Zen mid-sentence. The model (~40 MB download) is fetched once,
  the first time Zen starts.
* Online name spotting (last resort): every phrase goes to Google speech
  recognition and Zen wakes when it contains "Zen".
"""

import array
import json
import os
import re
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
RATE = 16000          # what the wake-word models expect
FRAME = 1280          # 80 ms of audio per wake-word check
WAKE_MODEL = os.getenv("ZEN_WAKE_MODEL", os.path.join(HERE, "models", "hey_zen.onnx"))
WAKE_THRESHOLD = float(os.getenv("ZEN_WAKE_THRESHOLD", "0.5"))
SPOTTER_NAME = "vosk-model-small-en-us-0.15"
SPOTTER_MODEL = os.getenv("ZEN_SPOTTER_MODEL", os.path.join(HERE, "models", SPOTTER_NAME))
SPOTTER_URL = f"https://alphacephei.com/vosk/models/{SPOTTER_NAME}.zip"
LANGUAGE = os.getenv("ZEN_LANGUAGE", "en-IN")
# How speech recognition tends to write the name: "Zen", "Xen", "Zenn".
NAME = re.compile(r"\b(?:(?:hey|hi|ok|okay)\s+)?(?:zen|xen|zenn)\b[\s,.]*", re.I)

# The spotter may only choose between these words. Words that sound like "Zen"
# ("seven", "then", "Jen", "zinc"...) give it something else to pick, so they
# don't wake Zen by mistake.
SOUNDALIKES = (
    "seven then when ten send sent den hen pen men again listen chosen dozen siri jen zinc zone "
    "sin seen sun son zoo zero seize season the a and in on hi hey okay ok it is what yes "
    "jim gym gin chen ken zack zach sam them themselves happen"
).split()
GRAMMAR = json.dumps(["hey zen", "okay zen", "zen"] + SOUNDALIKES + ["[unk]"])


class NameSpotter:
    """Listens to raw audio, offline, and says when someone called "Zen"."""

    MAX_BYTES = RATE * 2 * 15   # keep at most 15 s of the current phrase

    def __init__(self, model_dir=SPOTTER_MODEL):
        import vosk
        vosk.SetLogLevel(-1)
        self.vosk = vosk
        self.model = vosk.Model(model_dir)
        self.reset()

    def reset(self):
        self.rec = self.vosk.KaldiRecognizer(self.model, RATE, GRAMMAR)
        self.rec.SetWords(True)
        self.phrase = bytearray()   # audio of the phrase being heard right now
        self.heard = b""            # audio of the last phrase that contained "Zen"
        self.said_more = False      # ...and whether more words followed the name

    def feed(self, frame):
        """Add a chunk of 16 kHz mono audio. True when a finished phrase contained "Zen"."""
        self.phrase += frame
        del self.phrase[:-self.MAX_BYTES]
        if not self.rec.AcceptWaveform(bytes(frame)):
            return False
        result = json.loads(self.rec.Result())
        phrase, self.phrase = bytes(self.phrase), bytearray()
        words = [w.get("word") for w in result.get("result", [])]
        if "zen" in words:
            self.heard = phrase
            # Anything after the last "Zen" ("[unk]" = words it doesn't know) is a command.
            self.said_more = words[::-1].index("zen") > 0  # words after the last "zen"
            return True
        return False


def download_spotter(model_dir=SPOTTER_MODEL, url=SPOTTER_URL):
    """Fetch the offline speech model once (~40 MB). Returns True when it's ready."""
    if os.path.isdir(model_dir):
        return True
    import urllib.request
    parent = os.path.dirname(model_dir)
    os.makedirs(parent, exist_ok=True)
    zip_path = model_dir + ".zip"
    print("(Downloading my offline ears, about 40 MB, this only happens once...)")
    try:
        urllib.request.urlretrieve(url, zip_path)
        with zipfile.ZipFile(zip_path) as z:
            z.extractall(parent)
        return os.path.isdir(model_dir)
    except Exception as e:
        print(f"(Couldn't download the offline model: {type(e).__name__})")
        return False
    finally:
        if os.path.exists(zip_path):
            os.remove(zip_path)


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
        self.wake_model = self.spotter = None
        self.level = 0.0   # microphone loudness while waiting for the wake word, 0..1
        if use_wake_word:
            self.wake_model = self._load_wake_model()
            if not self.wake_model:
                self.spotter = self._load_spotter()
        self.wake_word = use_wake_word

    @property
    def offline_wake(self):
        """True when the wake word is heard on the laptop (and can interrupt Zen)."""
        return bool(self.wake_model or self.spotter)

    @staticmethod
    def _load_wake_model():
        if not os.path.exists(WAKE_MODEL):
            return None
        try:
            from openwakeword.model import Model
            return Model(wakeword_models=[WAKE_MODEL], inference_framework="onnx")
        except Exception as e:
            print(f"(Custom wake word unavailable ({type(e).__name__}).)")
            return None

    @staticmethod
    def _load_spotter():
        try:
            if download_spotter():
                return NameSpotter()
        except Exception as e:
            print(f"(Offline name spotter unavailable ({type(e).__name__}).)")
        print("(I'll listen for my name online with speech recognition instead.)")
        return None

    # ---- wake word ------------------------------------------------------------
    def heard_wake_word(self):
        """Read ~80 ms of audio; True if it finished a "Hey Zen". Needs an offline wake word."""
        if not self.offline_wake:
            return False
        frame = self.mic.stream.read(FRAME)
        samples = array.array("h", frame)[::8]
        self.level = min(1.0, (sum(x * x for x in samples) / max(1, len(samples))) ** 0.5 / 4000)
        if self.spotter:
            return self.spotter.feed(frame)
        import numpy as np
        scores = self.wake_model.predict(np.frombuffer(frame, dtype=np.int16))
        if max(scores.values(), default=0) >= WAKE_THRESHOLD:
            self.wake_model.reset()
            return True
        return False

    def wait_for_wake_word(self, poll=None):
        """Block until the wake word is heard. poll() returning text (e.g. typed in the HUD) wins.

        Returns "" when woken by voice, the command if it was said in the same
        breath ("Hey Zen, what's the time"), or the polled text.
        """
        if self.offline_wake:
            if self.spotter:
                self.spotter.reset()
            while True:
                if poll:
                    typed = poll()
                    if typed:
                        return typed
                if self.heard_wake_word():
                    return self._rest_of_phrase()
        # Online name spotting: listen to phrases and wake on one that contains "Zen".
        while True:
            if poll:
                typed = poll()
                if typed:
                    return typed
            said = self.hear(timeout=3, limit=8)
            rest = after_name(said)
            if rest is not None:
                return rest  # "" if they only said "Hey Zen"

    def _rest_of_phrase(self):
        """After the spotter fired: what was said after "Zen" in that same phrase."""
        if not self.spotter or not self.spotter.said_more:
            return ""  # just "Hey Zen": no need to ask Google anything
        audio = self.sr.AudioData(self.spotter.heard, RATE, 2)
        return after_name(self._transcribe(audio)) or ""

    # ---- speech to text ---------------------------------------------------------
    def hear(self, timeout=6, limit=12):
        """Listen for one phrase and return it as text ("" if nothing understood)."""
        try:
            audio = self.recognizer.listen(self.mic, timeout=timeout, phrase_time_limit=limit)
        except self.sr.WaitTimeoutError:
            return ""
        return self._transcribe(audio)

    def _transcribe(self, audio):
        sr = self.sr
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
