"""Zen's voice: natural neural speech that never blocks, with instant interruption.

Speaker.say(text) queues a sentence and returns at once. Up to three upcoming
sentences are turned into audio at the same time while the current one plays,
so long answers flow without gaps. Short phrases Zen says often are cached
on disk and play instantly the next time.

Voice: Microsoft's neural voices via edge-tts (default en-GB-RyanNeural, a
calm British voice), played through an always-open audio device
(miniaudio) for low latency. Offline, or without those packages, it falls back
to the built-in Windows voice (SAPI).
"""

import array
import asyncio
import ctypes
import hashlib
import json
import os
import queue
import re
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor

# Voices: (for English, for Urdu). The default is Ryan, a calm British voice; Urdu script (rare, since Zen
# answers in English) is read by a Pakistani voice. "change your voice to female/desi/american" switches.
VOICES = {
    "male": ("en-IN-PrabhatNeural", "ur-PK-AsadNeural"),
    "female": ("en-IN-NeerjaNeural", "ur-PK-UzmaNeural"),
    "british": ("en-GB-RyanNeural", "ur-PK-AsadNeural"),
    "american": ("en-US-AndrewNeural", "ur-PK-AsadNeural"),
}
_CHOICE_FILE = os.path.join(os.getenv("ZEN_DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
                            "voice_choice.txt")


def _load_choice():
    try:
        with open(_CHOICE_FILE, encoding="utf-8") as f:
            name = f.read().strip()
        return name if name in VOICES else "british"
    except OSError:
        return "british"


VOICE_CHOICE = _load_choice()
NEURAL_VOICE = os.getenv("ZEN_VOICE_NAME", "")   # set to force one voice for everything


def voice_for(text):
    """The voice for this sentence: the Urdu voice for Urdu script, otherwise the English one."""
    if NEURAL_VOICE:
        return NEURAL_VOICE
    english, urdu = VOICES[VOICE_CHOICE]
    return urdu if re.search(r"[\u0600-\u06FF]", text) else english


def choose_voice(name):
    """Switch voices ('male', 'female', 'british', 'american') and remember the choice."""
    global VOICE_CHOICE
    name = str(name).lower().strip()
    name = {"man": "male", "boy": "male", "pakistani": "male", "desi": "male", "woman": "female", "girl": "female",
            "lady": "female", "english": "british", "uk": "british", "us": "american", "usa": "american",
            "default": "british", "normal": "british", "old": "british", "previous": "british", "ryan": "british", "original": "british", "usual": "british"
            }.get(name, name)
    if name not in VOICES:
        return None
    VOICE_CHOICE = name
    try:
        os.makedirs(os.path.dirname(_CHOICE_FILE), exist_ok=True)
        with open(_CHOICE_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except OSError:
        pass
    return name
RATE = int(os.getenv("ZEN_VOICE_RATE", "0"))  # -10 slow ... 10 fast (0: normal speed, clearest)
SAMPLE_RATE = 24000
CACHE_DIR = os.path.join(os.getenv("ZEN_DATA_DIR") or os.path.join(os.path.dirname(os.path.abspath(__file__)), "data"),
                         "voice_cache")
CACHE_MAX_CHARS = 90
PRIVATE = False   # incognito: nothing said is cached on disk
_index_lock = threading.Lock()


def _remember_phrase(key, text):
    """Keep a list of which cached file says what, so a forgotten memory can be erased from the cache too."""
    with _index_lock:
        path = os.path.join(CACHE_DIR, "index.json")
        try:
            with open(path, encoding="utf-8") as f:
                index = json.load(f)
        except (FileNotFoundError, ValueError):
            index = {}
        index[key] = text
        with open(path, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False)


def forget_phrases(text):
    """Delete every cached phrase that contains `text`. Returns how many were deleted."""
    needle = str(text).lower()
    with _index_lock:
        path = os.path.join(CACHE_DIR, "index.json")
        try:
            with open(path, encoding="utf-8") as f:
                index = json.load(f)
        except (FileNotFoundError, ValueError):
            return 0
        gone = [k for k, said in index.items() if needle in said.lower()]
        for key in gone:
            try:
                os.remove(os.path.join(CACHE_DIR, key + ".mp3"))
            except OSError:
                pass
            del index[key]
        with open(path, "w", encoding="utf-8") as f:
            json.dump(index, f, ensure_ascii=False)
        return len(gone)


class Speaker:
    def __init__(self, neural=True):
        self.gen = 0                 # bumped by stop(); older queued sentences are dropped
        self.pending = 0             # sentences said but not finished playing
        self.lock = threading.Lock()
        self.play_q = queue.Queue()
        self.on_speaking = None      # callback(bool) for the HUD
        self.synth_pool = ThreadPoolExecutor(3, thread_name_prefix="voice-synth")
        self.neural = neural and os.getenv("ZEN_NEURAL_VOICE", "on").lower() not in ("off", "0", "no")
        if self.neural:
            try:
                import edge_tts  # noqa: F401
            except ModuleNotFoundError:
                self.neural = False
        self.out = None
        self.out_device = None   # the Windows speaker self.out was opened on
        if self.neural:
            try:
                import audio_devices
                self.out_device = audio_devices.speaker_id()
                self.out = _PcmOut()
            except Exception as e:  # no miniaudio: play mp3s with Windows' media player instead
                print(f"(fast audio output unavailable: {type(e).__name__})")
        threading.Thread(target=self._play_loop, daemon=True, name="voice-play").start()

    # ---- public -------------------------------------------------------------
    def say(self, text, on_start=None):
        """Queue a sentence. on_start() runs the moment it starts playing (so the screen can show the
        text in step with the voice); it also runs if the sentence is skipped, so no text is lost.
        Returns False when there was nothing speakable (then on_start is not called)."""
        text = _speakable(text)
        if not text:
            return False
        with self.lock:
            self.pending += 1
            gen = self.gen
        audio = None
        if self.neural:
            audio = _AudioJob(text)
            self.synth_pool.submit(audio.run)
        self.play_q.put((gen, audio, text, on_start))
        return True

    def busy(self):
        return self.pending > 0

    @property
    def level(self):
        """How loud Zen's voice is right now, 0 to 1 (for the frontend's visualiser)."""
        return self.out.level if self.out and self.busy() else 0.0

    @property
    def bands(self):
        """Zen's voice right now as 8 frequency bands, low to high, each 0 to 1."""
        return self.out.bands if self.out and self.busy() else _QUIET

    def stop(self):
        """Stop talking now and forget anything still queued."""
        with self.lock:
            self.gen += 1

    def wait(self, interrupted=None):
        """Block until everything is spoken. interrupted() -> True cuts it short."""
        while self.busy():
            if interrupted and interrupted():
                self.stop()
                break
            time.sleep(0.03)
        while self.busy():  # let the player notice the stop
            time.sleep(0.02)

    # ---- playback -------------------------------------------------------------
    def _follow_speaker(self):
        """Headphones plugged in or out since the last sentence: play through what Windows uses now."""
        if not self.out:
            return
        import audio_devices
        now = audio_devices.speaker_id()
        if not now or now == self.out_device:
            return
        try:
            fresh = _PcmOut()
        except Exception as e:
            print(f"(couldn't switch speakers: {e})")
            return
        old, self.out, self.out_device = self.out, fresh, now
        try:
            old.device.close()
        except Exception:
            pass
        print("(Switched to the speaker Windows is using now.)")

    def _done(self):
        with self.lock:
            self.pending = max(0, self.pending - 1)

    def _play_loop(self):
        sapi = None
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()
            sapi = comtypes.client.CreateObject("SAPI.SpVoice")
            sapi.Rate = max(-10, min(10, RATE))
        except Exception:
            sapi = None
        n = 0
        while True:
            gen, audio, text, on_start = self.play_q.get()
            started = [False]

            def start():   # show the words as they're spoken (once)
                if on_start and not started[0]:
                    started[0] = True
                    try:
                        on_start()
                    except Exception:
                        pass
            try:
                if gen != self.gen:
                    continue
                self._follow_speaker()
                cancelled = lambda: gen != self.gen  # noqa: E731
                if audio is not None and self.out:
                    # start playing as soon as the first audio arrives
                    if audio.first_chunk() and not cancelled():
                        if self.on_speaking:
                            self.on_speaking(True)
                        start()
                        self.out.play_stream(audio, cancelled)
                        continue
                mp3 = audio.all_audio() if audio is not None else None
                if audio is not None and not mp3 and audio.error:  # offline or service hiccup
                    print(f"(neural voice unavailable, using Windows voice: {type(audio.error).__name__})")
                    self.neural = False
                if cancelled():
                    continue
                if self.on_speaking:
                    self.on_speaking(True)
                start()
                if mp3:
                    n += 1
                    _play_mp3_file(mp3, f"jv{n}", cancelled)
                elif sapi:
                    sapi.Speak(text, 1)  # async
                    while not sapi.WaitUntilDone(30):
                        if cancelled():
                            sapi.Speak("", 3)  # purge
                            break
            except Exception as e:
                print(f"(speech error: {e})")
            finally:
                start()   # skipped or failed: still show the words
                self._done()
                if self.on_speaking and self.play_q.empty() and not self.busy():
                    self.on_speaking(False)


class _PcmOut:
    """An always-open speaker fed from memory: no start-up delay per sentence.

    Smooth on a slow connection or a busy laptop: it waits for a little audio before it starts
    (PREBUFFER), and if the audio runs short mid-sentence it pauses briefly to refill (REFILL)
    instead of stuttering through tiny gaps."""

    PREBUFFER = 0.5   # seconds of audio ready before a sentence starts
    REFILL = 0.3      # seconds to collect again after running dry mid-sentence

    def __init__(self):
        import miniaudio
        self.samples = array.array("h")
        self.pos = 0
        self.ready = False     # False: hold (play silence) until enough audio is buffered
        self.complete = True   # all of the sentence's audio has arrived
        self.level = 0.0     # loudness of the audio being played, 0..1
        self.bands = _QUIET  # its spectrum: 8 bands, low to high, each 0..1
        self.lock = threading.Lock()
        self.device = miniaudio.PlaybackDevice(output_format=miniaudio.SampleFormat.SIGNED16, nchannels=1,
                                               sample_rate=SAMPLE_RATE, buffersize_msec=200)
        feed = self._feed()
        next(feed)
        self.device.start(feed)

    def _feed(self):
        frames = yield b""
        while True:
            with self.lock:
                ahead = len(self.samples) - self.pos
                need = self.PREBUFFER if self.pos == 0 else self.REFILL
                if not self.ready and (self.complete or ahead >= need * SAMPLE_RATE):
                    self.ready = True
                if self.ready and not self.complete and ahead < frames:
                    self.ready = False   # ran dry before the end: wait for more instead of stuttering
                if self.ready:
                    chunk = self.samples[self.pos:self.pos + frames]
                    self.pos += len(chunk)
                else:
                    chunk = array.array("h")
            self.level = _loudness(chunk)
            self.bands = _bands(chunk) if self.level > 0.01 else _QUIET
            if len(chunk) < frames:  # nothing (more) to say yet: silence
                chunk.extend(array.array("h", bytes(2 * (frames - len(chunk)))))
            frames = yield chunk

    def play_stream(self, job, cancelled):
        """Play a sentence while its audio is still arriving, decoding as it comes."""
        with self.lock:
            self.samples, self.pos, self.ready, self.complete = array.array("h"), 0, False, False
        queued, last_decode = 0, 0.0
        for mp3_so_far, finished in job.progress():
            if cancelled():
                break
            # decoding the whole sentence so far is costly: at most ~6 times a second until the end
            if not finished and time.time() - last_decode < 0.15 and queued >= self.PREBUFFER * SAMPLE_RATE:
                continue
            last_decode = time.time()
            try:
                decoded = _decode(mp3_so_far)
            except Exception:
                if finished:
                    break
                continue  # not a whole frame yet
            # The last mp3 frame of a partial download may be incomplete: hold it back until the end.
            usable = len(decoded) if finished else max(0, len(decoded) - 2304)
            if usable > queued:
                with self.lock:
                    self.samples.extend(decoded[queued:usable])
                    if not finished and len(self.samples) >= self.PREBUFFER * SAMPLE_RATE and self.pos == 0:
                        self.ready = True
                queued = usable
        with self.lock:
            self.complete = True
        while True:
            with self.lock:
                if cancelled():
                    self.pos = len(self.samples)
                if self.pos >= len(self.samples):
                    break
            time.sleep(0.02)
        time.sleep(0.22)  # let the device's buffer drain


_QUIET = [0.0] * 8
_BAND_EDGES = None


def _bands(samples, count=8):
    """Split audio into `count` frequency bands (80 Hz to 8 kHz, spaced like hearing), each 0..1."""
    global _BAND_EDGES
    import numpy as np
    x = np.frombuffer(samples, dtype=np.int16).astype(np.float32) if not isinstance(samples, np.ndarray) else samples
    if len(x) < 64:
        return _QUIET
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1.0 / SAMPLE_RATE)
    if _BAND_EDGES is None or len(_BAND_EDGES) != count + 1:
        _BAND_EDGES = np.geomspace(80, 8000, count + 1)
    out = []
    for lo, hi in zip(_BAND_EDGES[:-1], _BAND_EDGES[1:]):
        band = spectrum[(freqs >= lo) & (freqs < hi)]
        energy = float(np.sqrt(np.mean(band ** 2))) if band.size else 0.0
        out.append(round(min(1.0, float(np.log1p(energy / 2000.0)) / 4.0), 3))
    return out


def _loudness(samples, step=6):
    """Rough loudness of 16-bit audio, 0..1: root mean square of every `step`-th sample."""
    picked = samples[::step]
    if not picked:
        return 0.0
    rms = (sum(x * x for x in picked) / len(picked)) ** 0.5
    return min(1.0, rms / 6000)


def _speakable(text):
    """Strip things that sound bad when read aloud (markdown, URLs)."""
    text = re.sub(r"https?://\S+", "", str(text))
    text = re.sub(r"[*_#`>|]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


class _AudioJob:
    """One sentence being turned into mp3 audio by the neural voice, readable while it downloads.

    Short phrases are cached on disk, so repeats are instant and work offline.
    """

    def __init__(self, text):
        self.text = text
        self.data = bytearray()
        self.finished = False
        self.error = None
        self.changed = threading.Condition()

    def run(self):
        cache = None
        try:
            if len(self.text) <= CACHE_MAX_CHARS:
                key = hashlib.sha1(f"{voice_for(self.text)}|{RATE}|{self.text}".encode()).hexdigest()
                cache = os.path.join(CACHE_DIR, key + ".mp3")
                if os.path.exists(cache):
                    with open(cache, "rb") as f:
                        self._add(f.read())
                    return
            asyncio.run(self._fetch())
            if not self.data:
                raise RuntimeError("empty audio")
            if cache and not PRIVATE:
                os.makedirs(CACHE_DIR, exist_ok=True)
                with open(cache, "wb") as f:
                    f.write(self.data)
                _remember_phrase(key, self.text)
        except Exception as e:
            self.error = e
        finally:
            with self.changed:
                self.finished = True
                self.changed.notify_all()

    async def _fetch(self):
        import edge_tts
        rate = f"{'+' if RATE >= 0 else ''}{RATE * 5}%"
        async for chunk in edge_tts.Communicate(self.text, voice_for(self.text), rate=rate).stream():
            if chunk["type"] == "audio":
                self._add(chunk["data"])

    def _add(self, data):
        with self.changed:
            self.data += data
            self.changed.notify_all()

    def first_chunk(self):
        """Wait for the first audio. False if it failed before any arrived."""
        with self.changed:
            self.changed.wait_for(lambda: self.data or self.finished)
            return bool(self.data)

    def progress(self):
        """Yield (all mp3 bytes so far, finished?) each time more audio arrives."""
        seen = 0
        while True:
            with self.changed:
                self.changed.wait_for(lambda: len(self.data) > seen or self.finished)
                data, finished = bytes(self.data), self.finished
            seen = len(data)
            yield data, finished
            if finished:
                return

    def all_audio(self):
        with self.changed:
            self.changed.wait_for(lambda: self.finished)
            return bytes(self.data) if self.data else None


def _decode(mp3):
    import miniaudio
    return miniaudio.decode(mp3, output_format=miniaudio.SampleFormat.SIGNED16,
                            nchannels=1, sample_rate=SAMPLE_RATE).samples


def _mci(command):
    buf = ctypes.create_unicode_buffer(128)
    ctypes.windll.winmm.mciSendStringW(command, buf, 127, 0)
    return buf.value


def _play_mp3_file(mp3, alias, cancelled):
    """Fallback player: Windows' built-in media control (slower to start)."""
    fd, path = tempfile.mkstemp(suffix=".mp3", prefix="zen_")
    with os.fdopen(fd, "wb") as f:
        f.write(mp3)
    _mci(f'open "{path}" type mpegvideo alias {alias}')
    try:
        _mci(f"play {alias}")
        time.sleep(0.05)
        while _mci(f"status {alias} mode") == "playing":
            if cancelled():
                _mci(f"stop {alias}")
                break
            time.sleep(0.03)
    finally:
        _mci(f"close {alias}")
        try:
            os.remove(path)
        except OSError:
            pass


class SentenceSplitter:
    """Collect streamed text and hand back whole sentences as soon as they're complete."""

    def __init__(self):
        self.buffer = ""

    def feed(self, chunk):
        self.buffer += chunk
        sentences = []
        # A sentence ends at . ! ? followed by a space, or at a line break.
        # Waiting for the space keeps "3.5" and "e.g." whole while text streams in.
        while True:
            m = re.search(r"[.!?](?=\s)|\n", self.buffer)
            if not m:
                break
            sentence, self.buffer = self.buffer[:m.end()].strip(), self.buffer[m.end():].lstrip()
            if sentence:
                sentences.append(sentence)
        return sentences

    def flush(self):
        rest, self.buffer = self.buffer.strip(), ""
        return [rest] if rest else []
