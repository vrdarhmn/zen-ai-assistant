"""Zen's inner life, made visible: emotions, a 3D memory map, and what each tool "is".

Everything here runs on the laptop, instantly and for free (no Claude calls):

* emotion(text)   -> how a reply feels: valence (-1 sad .. 1 happy), arousal
                     (0 calm .. 1 excited) and confidence (0 unsure .. 1 sure).
                     The frontend blends the core's look between these, and makes
                     it flicker when Zen isn't sure.
* memory_map()    -> every memory and note as a star with a 3D position. Related
                     memories land near each other ("constellations"), older ones
                     drift further out and dim, important ones glow brighter.
* related(text)   -> which memories a reply or question touches, so the frontend
                     can light them up and draw a beam to the answer.
* tool_kind(name) -> what a skill looks like when it runs: a probe flying off to
                     the web, a document being pulled in, a pulse through the system...
"""

import datetime
import math
import re

import skills

WORD = re.compile(r"[a-z][a-z']+")
STOP = set("""a an the and or but if then so of to in on at by for with from about into over after before
is are was were be been being am do does did have has had i you he she it we they me my your our their
this that these those there here what which who whom when where why how not no yes can could will would
should may might must just also very really too than as up down out off again more most some any all
each both few other such only own same i'm it's that's don't can't won't i've you're""".split())

POSITIVE = set("""great good nice awesome amazing love happy glad well done congrats congratulations excellent
perfect wonderful fantastic brilliant fun enjoy enjoyed yay cool sure ready success successful finished complete
completed ticked welcome thanks thank beautiful calm sunny clear win won best proud""".split())
NEGATIVE = set("""sorry sad bad unfortunately couldn't can't cannot failed fail error problem wrong missing
unable lost late tired sick rain storm low critical warning danger hurt broken worse worst no not""".split())
EXCITED = set("""wow amazing awesome incredible urgent alert now quickly hurry immediately breaking alarm
deadline exciting excited congratulations congrats""".split())
HEDGES = ("maybe", "perhaps", "might", "not sure", "i think", "i guess", "possibly", "probably", "it seems",
          "i'm not certain", "i couldn't", "i can't", "i don't know", "i don't remember", "not sure",
          "couldn't find", "i don't have")


def _words(text):
    return WORD.findall(str(text).lower())


# ---- emotion -------------------------------------------------------------------
def emotion(text):
    """How a reply feels, from its words: {"valence", "arousal", "confidence", "mood"}."""
    text = str(text or "")
    lower = text.lower()
    words = _words(text)
    n = max(1, len(words))
    pos = sum(w in POSITIVE for w in words)
    neg = sum(w in NEGATIVE for w in words)
    valence = max(-1.0, min(1.0, (pos - neg) / max(2.0, math.sqrt(n))))
    excite = sum(w in EXCITED for w in words) + text.count("!")
    arousal = max(0.0, min(1.0, 0.25 + 0.25 * excite + 0.15 * (pos + neg) / math.sqrt(n)))
    hedges = sum(lower.count(h) for h in HEDGES) + (1 if text.strip().endswith("?") else 0)
    confidence = max(0.15, min(1.0, 1.0 - 0.3 * hedges))
    if confidence < 0.6:
        mood = "unsure"
    elif valence > 0.3:
        mood = "excited" if arousal > 0.6 else "happy"
    elif valence < -0.3:
        mood = "concerned"
    else:
        mood = "curious" if "?" in text else "calm"
    return {"valence": round(valence, 2), "arousal": round(arousal, 2),
            "confidence": round(confidence, 2), "mood": mood}


# ---- memories ------------------------------------------------------------------
IMPORTANT = set("""birthday important exam deadline anniversary password never always love allergic allergy
favourite favorite family mom mum dad mother father sister brother friend wedding goal dream startup
project plan""".split())


def memories():
    """Everything Zen remembers: facts (memory.json) and notes (notes.txt), oldest first."""
    items = []
    for i, m in enumerate(skills._load_json("memory.json", [])):
        items.append({"id": f"m{i}", "kind": "memory", "text": m.get("fact", ""), "date": m.get("saved", "")})
    try:
        with open(skills._data_path("notes.txt"), encoding="utf-8-sig") as f:
            for i, line in enumerate(l.strip() for l in f if l.strip()):
                stamp = re.match(r"^\[([^\]]+)\]\s*", line)
                date = stamp.group(1)[:10] if stamp else ""
                items.append({"id": f"n{i}", "kind": "note", "text": line[stamp.end():] if stamp else line,
                              "date": date})
    except FileNotFoundError:
        pass
    return [m for m in items if m["text"].strip()]


def _importance(text):
    words = set(_words(text))
    score = 0.35 + 0.2 * len(words & IMPORTANT) + (0.15 if "!" in text else 0) + min(0.2, len(text) / 400)
    return round(min(1.0, score), 2)


def _age_days(date):
    try:
        return max(0, (datetime.date.today() - datetime.date.fromisoformat(date[:10])).days)
    except (ValueError, TypeError):
        return 30


def memory_map(items=None):
    """Each memory with a 3D position (x, y, z), brightness and age, ready to draw as stars.

    Similar memories (sharing words) end up close together: their word vectors
    are projected to 3D with PCA. Age pushes a star outwards from the centre.
    """
    import numpy as np

    items = memories() if items is None else items
    if not items:
        return []
    docs = [[w for w in _words(m["text"]) if w not in STOP and len(w) > 2] for m in items]
    vocab = sorted({w for d in docs for w in d})
    if len(items) >= 3 and len(vocab) >= 3:
        index = {w: i for i, w in enumerate(vocab)}
        df = np.zeros(len(vocab))
        for d in docs:
            for w in set(d):
                df[index[w]] += 1
        idf = np.log((1 + len(docs)) / (1 + df)) + 1
        X = np.zeros((len(docs), len(vocab)))
        for r, d in enumerate(docs):
            for w in d:
                X[r, index[w]] += 1
        X *= idf
        X /= np.maximum(np.linalg.norm(X, axis=1, keepdims=True), 1e-9)
        X -= X.mean(axis=0)
        _, _, vt = np.linalg.svd(X, full_matrices=False)
        coords = X @ vt[:3].T
        if coords.shape[1] < 3:
            coords = np.hstack([coords, np.zeros((len(items), 3 - coords.shape[1]))])
        coords /= max(1e-9, np.abs(coords).max())
        # a little deterministic spread so identical memories don't sit on top of each other
        golden = math.pi * (3 - math.sqrt(5))
        for i in range(len(items)):
            coords[i] += 0.12 * np.array([math.cos(golden * i), math.sin(golden * i), ((i * 0.618) % 1) - 0.5])
    else:  # too few to compare: spread them on a sphere
        golden = math.pi * (3 - math.sqrt(5))
        n = len(items)
        coords = np.array([[math.cos(golden * i) * math.sqrt(1 - ((1 - (i + 0.5) / n * 2) ** 2)),
                            1 - (i + 0.5) / n * 2,
                            math.sin(golden * i) * math.sqrt(1 - ((1 - (i + 0.5) / n * 2) ** 2))]
                           for i in range(n)])
    stars = []
    for m, c in zip(items, coords):
        age = _age_days(m["date"])
        spread = 6.0 + min(6.0, math.log1p(age) * 1.6)        # older memories drift further out
        norm = float(np.linalg.norm(c)) or 1.0
        pos = c / norm * spread * (0.55 + 0.45 * min(1.0, norm))
        stars.append({**m, "x": round(float(pos[0]), 3), "y": round(float(pos[1]), 3), "z": round(float(pos[2]), 3),
                      "importance": _importance(m["text"]), "age": age})
    return stars


def related(text, items=None, minimum=2):
    """Ids of memories that share at least `minimum` meaningful words with `text`."""
    words = {w for w in _words(text) if w not in STOP and len(w) > 2}
    if not words:
        return []
    out = []
    for m in memories() if items is None else items:
        mw = {w for w in _words(m["text"]) if w not in STOP and len(w) > 2}
        shared = len(words & mw)
        if shared >= min(minimum, len(mw)) and shared > 0:
            out.append(m["id"])
    return out


def about(topic, items=None):
    """Memories about a topic, oldest first (for a guided tour through the palace)."""
    items = memories() if items is None else items
    words = [w for w in _words(topic) if w not in STOP and len(w) > 2]
    if not words:
        return items
    hits = [m for m in items if any(w in m["text"].lower() for w in words)]
    return sorted(hits, key=lambda m: m["date"])


# ---- what tools look like ----------------------------------------------------------
TOOL_KINDS = {
    "search": ("web_search", "search", "google", "wikipedia", "news", "weather", "define", "translate", "youtube",
               "instagram", "lookup", "currency", "stock"),
    "memory": ("remember", "recall", "forget", "note", "memory", "contact"),
    "document": ("read", "file", "folder", "pdf", "document", "summar", "screen", "camera", "look"),
    "message": ("whatsapp", "email", "message", "send"),
    "media": ("play", "music", "song", "volume", "pause", "media", "joke"),
    "time": ("time", "timer", "remind", "alarm", "focus", "routine", "briefing", "task"),
    "system": ("open", "close", "shutdown", "restart", "lock", "battery", "system", "app", "dark", "brightness",
               "wifi", "bluetooth", "screenshot", "calcul", "math"),
}


def tool_kind(name):
    name = str(name or "").lower()
    for kind, hints in TOOL_KINDS.items():
        if any(h in name for h in hints):
            return kind
    return "system"
