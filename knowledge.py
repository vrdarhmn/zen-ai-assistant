"""Zen's knowledge base (RAG): search your own documents, notes and memories by meaning.

Put files in Zen's "knowledge" folder (say "open my knowledge folder"), or say
"learn the file lecture3.pdf". Zen splits them into short passages and turns each
passage into a list of numbers (an "embedding") that captures its meaning. A question
is turned into numbers the same way, and the passages closest in meaning are handed to
the AI brain, so it answers from YOUR material (lecture notes, assignments, CV...)
and says which file the answer came from.

Embeddings come from, in order of preference:
  1. Ollama on this laptop (free, offline, private): an embedding model such as
     embeddinggemma or nomic-embed-text,
  2. Gemini's free embedding model (online),
  3. plain keyword matching, so it still works with neither.

Reads .txt, .md, .pdf, .docx, .csv, .json, .py, .html and similar text files.
Everything is stored in data/knowledge_index.json, on this laptop.
"""

import json
import math
import os
import re
import threading
import time
import urllib.request
import zipfile

import skills
from skills import skill, publish, _data_path

TEXT_TYPES = (".txt", ".md", ".csv", ".json", ".py", ".js", ".ts", ".java", ".c", ".cpp", ".cs", ".html",
              ".css", ".sql", ".tex", ".rst", ".log", ".ini", ".yaml", ".yml")
DOC_TYPES = TEXT_TYPES + (".pdf", ".docx")
CHUNK, OVERLAP = 900, 150          # characters per passage, and how much neighbours share
MAX_FILE_MB = 25
OLLAMA = os.getenv("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
OLLAMA_EMBED = ("embeddinggemma", "nomic-embed-text", "mxbai-embed-large", "all-minilm")
_lock = threading.RLock()


def folder():
    path = _data_path("knowledge", "x")
    return os.path.dirname(path)


def _index_path():
    return _data_path("knowledge_index.json")


def _load():
    try:
        with open(_index_path(), encoding="utf-8-sig") as f:
            return json.load(f)
    except (FileNotFoundError, ValueError):
        return {"embedder": None, "files": {}, "chunks": []}


def _save(index):
    tmp = _index_path() + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(index, f)
    os.replace(tmp, _index_path())


# ---- reading files --------------------------------------------------------------------

def read_text(path):
    """The text of a document, or "" if it can't be read."""
    ext = os.path.splitext(path)[1].lower()
    if os.path.getsize(path) > MAX_FILE_MB * 1024 * 1024:
        return ""
    if ext == ".pdf":
        from pypdf import PdfReader
        reader = PdfReader(path)
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    if ext == ".docx":
        with zipfile.ZipFile(path) as z:
            xml = z.read("word/document.xml").decode("utf-8", "replace")
        xml = re.sub(r"</w:p>", "\n", xml)
        return re.sub(r"<[^>]+>", "", xml)
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def chunks_of(text):
    """Split text into overlapping passages, preferring to cut at paragraph or sentence ends."""
    text = re.sub(r"[ \t]+", " ", re.sub(r"\r", "", text)).strip()
    text = re.sub(r"\n{3,}", "\n\n", text)
    out, start = [], 0
    while start < len(text):
        end = min(len(text), start + CHUNK)
        if end < len(text):
            cut = max(text.rfind("\n\n", start + CHUNK // 2, end), text.rfind(". ", start + CHUNK // 2, end))
            if cut > start:
                end = cut + 1
        piece = text[start:end].strip()
        if len(piece) > 30:
            out.append(piece)
        if end >= len(text):
            break
        start = max(end - OVERLAP, start + 1)
    return out


# ---- embeddings -------------------------------------------------------------------------

def _post(url, body, headers=None, timeout=60):
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def _ollama_models():
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=2) as r:
            return [m["name"] for m in json.loads(r.read()).get("models", [])]
    except Exception:
        return []


def embedder():
    """Which embedding model to use right now: 'ollama:<name>', 'gemini:<name>' or None (keywords)."""
    names = _ollama_models()
    for want in OLLAMA_EMBED:
        hit = next((n for n in names if n.split(":")[0] == want), None)
        if hit:
            return "ollama:" + hit
    if os.getenv("GEMINI_API_KEY", "").strip():
        return "gemini:gemini-embedding-001"
    return None


def embed(texts, which):
    """Embeddings for a list of texts with the given embedder."""
    kind, name = which.split(":", 1)
    if kind == "ollama":
        vectors = []
        for i in range(0, len(texts), 16):
            vectors += _post(OLLAMA + "/api/embed", {"model": name, "input": texts[i:i + 16]}, timeout=300)["embeddings"]
        return vectors
    key = os.getenv("GEMINI_API_KEY", "").strip()
    vectors = []
    for i in range(0, len(texts), 50):
        body = {"requests": [{"model": f"models/{name}", "content": {"parts": [{"text": t}]},
                              "outputDimensionality": 768} for t in texts[i:i + 50]]}
        d = _post(f"https://generativelanguage.googleapis.com/v1beta/models/{name}:batchEmbedContents", body,
                  headers={"x-goog-api-key": key})
        vectors += [e["values"] for e in d["embeddings"]]
    return vectors


def _norm(v):
    n = math.sqrt(sum(x * x for x in v)) or 1.0
    return [round(x / n, 5) for x in v]


def _cosine(a, b):
    return sum(x * y for x, y in zip(a, b))


WORD = re.compile(r"[a-z0-9]{3,}")
STOP = {"the", "and", "for", "are", "was", "with", "that", "this", "what", "from", "have", "has", "you", "your",
        "about", "which", "when", "where", "who", "how", "does", "did", "can", "will", "into", "than", "then", "there"}


def _keyword_score(query, text):
    q = [w for w in WORD.findall(query.lower()) if w not in STOP]
    if not q:
        return 0.0
    t = text.lower()
    hits = sum(1 for w in q if w in t)
    return hits / len(q) + 0.1 * sum(t.count(w) for w in q) / (1 + len(t) / 500)


# ---- building the index -------------------------------------------------------------------

def _sources():
    """(source name, text, stamp) for every document, plus notes and memories."""
    found = []
    for root, _, files in os.walk(folder()):
        for f in sorted(files):
            path = os.path.join(root, f)
            if f.lower().endswith(DOC_TYPES):
                found.append((os.path.relpath(path, folder()), path, os.path.getmtime(path)))
    return found


def _personal():
    """Notes and memories as extra passages (small, so always re-read)."""
    items = []
    for m in skills._load_json("memory.json", []):
        if m.get("fact"):
            items.append(("my memories", f"{m['fact']} (saved {m.get('saved', '')})"))
    try:
        with open(_data_path("notes.txt"), encoding="utf-8") as f:
            for line in f:
                if line.strip():
                    items.append(("my notes", line.strip()))
    except FileNotFoundError:
        pass
    return items


def refresh(progress=None):
    """Bring the index up to date: new and changed files are read and embedded again,
    deleted ones are dropped. Returns (files, passages, embedder)."""
    import life
    with _lock:
        index = _load()
        which = embedder()
        if index.get("embedder") != which:   # a different model: its numbers aren't comparable, start again
            index = {"embedder": which, "files": {}, "chunks": []}
        current = {name: (path, stamp) for name, path, stamp in _sources()}
        keep = [c for c in index["chunks"] if c["source"] in current and index["files"].get(c["source"]) == current[c["source"]][1]
                and not c.get("personal")]
        known = {c["source"] for c in keep}
        new = []
        for name, (path, stamp) in current.items():
            if name in known and index["files"].get(name) == stamp:
                continue
            try:
                text = read_text(path)
            except Exception:
                text = ""
            for i, piece in enumerate(chunks_of(text)):
                new.append({"source": name, "part": i + 1, "text": piece})
            index["files"][name] = stamp
            if progress:
                progress(name)
        personal_now = set() if life.private() else set(_personal())
        old_personal = {(c["source"], c["text"]): c for c in index["chunks"] if c.get("personal")}
        keep += [c for key, c in old_personal.items() if key in personal_now]   # unchanged: no need to embed again
        new += [{"source": src, "part": 0, "text": text, "personal": True}
                for src, text in personal_now if (src, text) not in old_personal]
        if which and new:
            try:
                vectors = embed([c["text"] for c in new], which)
                for c, v in zip(new, vectors):
                    c["vec"] = _norm(v)
            except Exception:
                which = None   # the embedder failed: keyword search still works
        index["chunks"] = keep + new
        index["embedder"] = which if all("vec" in c for c in index["chunks"]) else None
        index["files"] = {k: v for k, v in index["files"].items() if k in current}
        _save(index)
        return len(current), len(index["chunks"]), index["embedder"]


def search(query, k=4):
    """The k passages most related to the query: [(score, source, part, text)]."""
    with _lock:
        index = _load()
    chunks = index.get("chunks", [])
    if not chunks:
        return []
    scored = []
    which = index.get("embedder")
    if which:
        try:
            q = _norm(embed([query], which)[0])
            for c in chunks:
                if "vec" in c:
                    scored.append((_cosine(q, c["vec"]) + 0.15 * _keyword_score(query, c["text"]), c))
        except Exception:
            scored = []
    if not scored:
        scored = [(_keyword_score(query, c["text"]), c) for c in chunks]
        scored = [s for s in scored if s[0] > 0]
    scored.sort(key=lambda s: -s[0])
    return [(round(s, 3), c["source"], c.get("part", 0), c["text"]) for s, c in scored[:k]]


# ---- skills ----------------------------------------------------------------------------------

@skill("Search the user's own documents, notes and memories by meaning (their knowledge base: lecture notes, "
       "assignments, PDFs, Word files...). Use it whenever they ask about their files, studies or anything they "
       "may have saved, then answer from the passages and say which file it came from.",
       {"question": {"type": "string", "description": "What to look for, in plain words."}}, required=["question"])
def search_my_documents(question):
    refresh()
    hits = search(str(question), k=4)
    if not hits:
        return ("Your knowledge base is empty. Put files in the knowledge folder (say 'open my knowledge folder') "
                "or say 'learn the file' and its name.")
    publish("knowledge", [{"source": s, "part": p, "score": sc} for sc, s, p, _ in hits])
    return "Passages from your files: " + " | ".join(
        f"[{source}{f', part {part}' if part else ''}] {text[:700]}" for score, source, part, text in hits)


@skill("Add a document to the user's knowledge base so Zen can answer questions from it. Give a full path, or "
       "part of a file name to find it in Desktop, Documents and Downloads.",
       {"file": {"type": "string", "description": "Full path or part of the file name, e.g. 'lecture 3' or 'CV.pdf'."}},
       required=["file"])
def learn_document(file):
    import shutil
    path = str(file).strip().strip('"')
    if not os.path.isfile(path):
        found = skills.find_file(path)
        paths = [p for p in re.findall(r"[A-Za-z]:\\[^;]+", found) if p.lower().endswith(DOC_TYPES)]
        if not paths:
            return f"I couldn't find a document called {file}. I can read PDF, Word, text and code files."
        path = paths[0].strip()
    if not path.lower().endswith(DOC_TYPES):
        return "I can read PDF, Word, text and code files, but not that kind of file."
    target = os.path.join(folder(), os.path.basename(path))
    if os.path.abspath(path) != os.path.abspath(target):
        shutil.copy2(path, target)
    files, passages, which = refresh()
    how = "by meaning" if which else "by keywords"
    return f"I've read {os.path.basename(path)}. Your knowledge base now has {files} files, and I search it {how}."


@skill("Say which documents are in the user's knowledge base.")
def list_documents():
    names = [name for name, _, _ in _sources()]
    if not names:
        return "Your knowledge base is empty. Say 'learn the file' and a name, or put files in the knowledge folder."
    return f"You have {len(names)} documents: " + ", ".join(names[:20]) + ("..." if len(names) > 20 else "") + "."


@skill("Remove a document from the user's knowledge base (the original file elsewhere is not touched).",
       {"name": {"type": "string", "description": "Part of the document's name."}}, required=["name"])
def forget_document(name):
    needle = str(name).lower().strip()
    gone = []
    for source, path, _ in _sources():
        if needle and needle in source.lower():
            os.remove(path)
            gone.append(source)
    if not gone:
        return f"There's no document called {name} in your knowledge base."
    refresh()
    return "Removed " + ", ".join(gone) + " from your knowledge base."


@skill("Open the knowledge folder, where the user can drop documents for Zen to learn.")
def open_knowledge_folder():
    os.startfile(folder())
    return "Here's your knowledge folder. Drop PDFs, Word files or notes in it, and I'll read them."
