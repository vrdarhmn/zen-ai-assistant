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
import time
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
# Tried in order when the first can't make out the words. ZEN_LANGUAGES="en-IN,ur-PK,en-US" to change.
LANGUAGES = [x.strip() for x in os.getenv("ZEN_LANGUAGES", f"{LANGUAGE},ur-PK").split(",") if x.strip()]


def voice_log(event):
    """A short diary of what the microphone heard (data/voice.log), to find out why a voice command was
    missed. Kept small, and nothing is written in incognito."""
    try:
        import life
        if life.private():
            return
    except Exception:
        pass
    try:
        folder = os.getenv("ZEN_DATA_DIR") or os.path.join(HERE, "data")
        path = os.path.join(folder, "voice.log")
        if os.path.exists(path) and os.path.getsize(path) > 200_000:
            os.replace(path, path + ".old")
        with open(path, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(event) + "\n")
    except OSError:
        pass


# How speech recognition tends to write the name: "Zen", "Xen", "Zenn".
NAME = re.compile(r"(?:\b(?:(?:hey|hi|ok|okay)\s+)?(?:zen|xen|zenn)\b|(?:ہے\s+)?زین)[\s,.،]*", re.I)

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
    learned = frozenset()       # replaced per user by load_learned()

    def __init__(self, model_dir=SPOTTER_MODEL):
        import vosk
        vosk.SetLogLevel(-1)
        self.vosk = vosk
        self.model = vosk.Model(model_dir)
        self.learned = load_learned()   # how this user's "Zen" sounds to the spotter ("learn my voice")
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
        at = wake_index(words, self.learned)
        if at is not None:
            self.heard = phrase
            # Anything after the name ("[unk]" = words it doesn't know) is a command.
            self.said_more = at < len(words) - 1
            return True
        return False


CALLS = ("hey", "okay", "ok", "hi")
# How "Zen" often sounds to the (American) offline model in South Asian and other accents. Accepted only
# right after "hey"/"okay", so everyday words don't wake Zen.
ACCENTS = frozenset({"jen", "seen", "sin", "zinc", "zone"})


def wake_index(words, learned=()):
    """Where the name is in the spotter's words: "zen" anywhere, or a word this user's "Zen" sounds
    like (learned with "learn my voice") right after "hey"/"okay". None if the name isn't there."""
    for i in range(len(words) - 1, -1, -1):
        if words[i] == "zen" or ((words[i] in learned or words[i] in ACCENTS) and i > 0 and words[i - 1] in CALLS):
            return i
    return None


def learned_path():
    return os.path.join(os.getenv("ZEN_DATA_DIR") or os.path.join(HERE, "data"), "wake_words.json")


def load_learned():
    try:
        with open(learned_path(), encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def learn_from_recordings(model, recordings):
    """Given a few recordings of the user saying "Hey Zen", return (times "zen" was heard, the words their
    "Zen" sounded like instead). Those words are then accepted after "hey"/"okay"."""
    import vosk
    clear, heard_as = 0, []
    for pcm in recordings:
        rec = vosk.KaldiRecognizer(model, RATE, GRAMMAR)
        rec.SetWords(True)
        rec.AcceptWaveform(bytes(pcm))
        words = [w.get("word") for w in json.loads(rec.FinalResult()).get("result", [])]
        voice_log(f"learning my voice: heard {words}")
        if "zen" in words:
            clear += 1
            continue
        for i, w in enumerate(words):
            if i > 0 and words[i - 1] in CALLS and w not in CALLS and w != "[unk]":
                heard_as.append(w)
                break
    return clear, heard_as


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


MIN_ENERGY = 80   # quietest loudness counted as speech (a normal voice is in the hundreds or thousands)


class Listener:
    def __init__(self, use_wake_word=True):
        import speech_recognition as sr
        self.sr = sr
        self.recognizer = sr.Recognizer()
        # Patient: a pause to think mid-sentence doesn't cut you off (ZEN_PAUSE seconds of quiet ends it)
        self.recognizer.pause_threshold = float(os.getenv("ZEN_PAUSE", "1.3"))
        self.recognizer.non_speaking_duration = 0.6
        # Off: on a noise-suppressed mic the quiet between words is pure zeros, which drags an adapting
        # threshold down to 0, and then any cough or chair creak counts as speech. Calibrated once
        # (and again when the microphone changes), with a floor (MIN_ENERGY) instead.
        self.recognizer.dynamic_energy_threshold = False
        self.mic = sr.Microphone(sample_rate=RATE, chunk_size=FRAME)
        self.mic.__enter__()  # keep the microphone open: no start-up delay per command
        print("(Calibrating the microphone, please stay quiet for a second...)")
        self.recognizer.adjust_for_ambient_noise(self.mic, duration=0.8)
        self.unclear = False   # the last hear() caught speech but no words could be made out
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
        self._watch_silence(frame)
        self._follow_microphone()
        if self.spotter:
            return self.spotter.feed(frame)
        import numpy as np
        scores = self.wake_model.predict(np.frombuffer(frame, dtype=np.int16))
        if max(scores.values(), default=0) >= WAKE_THRESHOLD:
            self.wake_model.reset()
            return True
        return False

    # ---- a microphone that went dead ------------------------------------------------
    # A real microphone always hears a little noise. (Near) zeros mean the sound is cut off before it
    # reaches us: the laptop's mic-mute key, another app holding the mic, or a headset that was
    # unplugged. Reopen the microphone; if it stays silent, tell the user instead of ignoring them.
    DEAD_AFTER = 15.0  # seconds of near silence before reopening; twice that before a note on screen
    # (noise-suppressed mics send zeros in a quiet room, so this must be patient and never nag)
    DEAD_PEAK = 16     # a working mic in a quiet room still peaks in the hundreds; a muted one stays near 0
    WARN_EVERY = 600   # seconds: say it at most this often

    def _watch_silence(self, frame):
        if self.zen_speaking():   # Zen's own voice says nothing about the microphone
            return
        samples = array.array("h", bytes(frame))
        peak = max(max(samples, default=0), -min(samples, default=0))
        if peak > self.DEAD_PEAK:
            self._loud_frames = getattr(self, "_loud_frames", 0) + 1
            if self._loud_frames < 3:   # a lone click (e.g. reopening the mic) isn't a working microphone
                return
            if getattr(self, "_mic_warned", False) and self._loud_frames >= 6:   # half a second of real sound
                self._mic_warned = False
                if self.on_mic_problem:
                    self.on_mic_problem("My microphone is working again.", quiet=True)
            self._silent_frames = 0   # the mic is alive
            return
        self._loud_frames = 0
        self._silent_frames = getattr(self, "_silent_frames", 0) + 1
        seconds = self._silent_frames * FRAME / RATE
        if seconds >= self.DEAD_AFTER and not getattr(self, "_reopened", False):
            self._reopened = True
            self._reopen_mic()
        elif seconds >= self.DEAD_AFTER * 2 and not getattr(self, "_mic_warned", False):
            self._mic_warned = True
            self._reopened = False   # try reopening again next time it goes quiet
            self._silent_frames = 0
            now = time.time()
            if self.on_mic_problem and now - getattr(self, "_warned_at", -1e9) >= self.WARN_EVERY:
                self._warned_at = now
                self.on_mic_problem("I haven't heard any sound from the microphone for a while. If you're talking "
                                    "to me, check the mic mute key or whether another app is using it.", quiet=True)

    zen_speaking = staticmethod(lambda: False)   # set by Zen: True while it is talking

    on_mic_problem = None   # callback(message, quiet=False), set by Zen to show (and say) it

    CHECK_DEVICE_EVERY = 2.0   # seconds between "is Windows still using the same microphone?"

    def _follow_microphone(self):
        """A headset plugged in or out: listen on the microphone Windows uses now."""
        now = time.monotonic()
        if now - getattr(self, "_device_checked", 0.0) < self.CHECK_DEVICE_EVERY:
            return
        self._device_checked = now
        try:
            import audio_devices
            current = audio_devices.microphone_id()
        except Exception:
            return
        if not current:
            return
        known = getattr(self, "_mic_device", None)
        self._mic_device = current
        if known and current != known:
            voice_log("Windows switched microphones; following it")
            self._reopen_mic(switch=True)

    def _reopen_mic(self, switch=False):
        # PortAudio reads the device list only when nothing has it open, so to reach a *new* default
        # microphone the old one must close first. Otherwise open the new one first and keep the old
        # one if that fails.
        if switch:
            try:
                self.mic.__exit__(None, None, None)
            except Exception:
                pass
        try:
            fresh = self.sr.Microphone(sample_rate=RATE, chunk_size=FRAME)   # the current default device
            fresh.__enter__()
        except Exception as e:   # keep the old one rather than none at all
            print(f"(Couldn't reopen the microphone: {e})")
            if switch:   # the old one is closed: get it back
                try:
                    self.mic.__enter__()
                except Exception:
                    pass
            return
        if switch:
            self.mic = fresh
            try:   # a new microphone has its own background hiss
                self.recognizer.adjust_for_ambient_noise(self.mic, duration=0.5)
            except Exception:
                pass
            print("(Switched to the microphone Windows is using now.)")
            return
        old, self.mic = self.mic, fresh
        try:
            old.__exit__(None, None, None)
        except Exception:
            pass
        print("(Reopened the microphone.)")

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
                    rest = self._rest_of_phrase()
                    voice_log(f"woke on the name; same breath: {rest!r}")
                    return rest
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
    def hear(self, timeout=8, limit=25):
        """Listen for one phrase and return it as text ("" if nothing understood)."""
        self.unclear = False
        # Noise-suppressed mics calibrate to 0 in a quiet room; at 0 any hiss (e.g. from a headset)
        # would count as speech and the listening would never end. Keep a small floor.
        self.recognizer.energy_threshold = max(self.recognizer.energy_threshold, MIN_ENERGY)
        try:
            audio = self.recognizer.listen(self.mic, timeout=timeout, phrase_time_limit=limit)
        except self.sr.WaitTimeoutError:
            voice_log(f"listened {timeout}s: no speech (sound level never passed {self.recognizer.energy_threshold:.0f})")
            return ""
        text = self._transcribe(audio)
        voice_log(f"heard {len(audio.frame_data) / (2 * RATE):.1f}s of speech -> {text!r}")
        self.unclear = not text
        return text

    def _transcribe(self, audio):
        """Speech to text for any accent: South Asian English first (en-IN copes well with Pakistani,
        Indian and most other accents), then Urdu, so English, Urdu and mixed speech all work."""
        sr = self.sr
        for language in LANGUAGES:
            try:
                text = self.recognizer.recognize_google(audio, language=language)
                if text.strip():
                    if language != LANGUAGES[0]:
                        voice_log(f"understood as {language}")
                    return text
            except sr.UnknownValueError:
                continue
            except sr.RequestError as e:
                print("(speech recognition service unreachable)")
                voice_log(f"speech recognition service unreachable: {e}")
                return ""
        return ""


def after_name(said):
    """If `said` contains the wake name, return what came after it ("" if nothing); else None.

    "hey zen what's the time" -> "what's the time";  "a dozen eggs" -> None
    """
    m = NAME.search(said or "")
    return said[m.end():].strip() if m else None
