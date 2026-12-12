"""Zen's brain: Google Gemini answers questions and uses Zen's skills as tools.

Every skill in skills.py is offered to Gemini as a tool, so a request like
"remind me to call Ammi when it's 5 o'clock" or "is it colder in Lahore than
Karachi?" makes Gemini call the right skills, then answer in one or two
spoken sentences. Gemini can also search Google for up-to-date facts and look
at screenshots or webcam photos.

Uses Gemini's free tier: put GEMINI_API_KEY=... in the .env file (a free key from
https://aistudio.google.com/apikey). It talks to Gemini's web API directly, so no
extra package is needed.
"""

import base64
import json
import os
import socket
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import skills

API = "https://generativelanguage.googleapis.com/v1beta"
WEB_SEARCH = os.getenv("ZEN_WEB_SEARCH", "on").lower() not in ("off", "0", "false", "no")
MAX_TOOL_ROUNDS = 8  # stop a runaway chain of tool calls
# Fast, free models, best first. ZEN_GEMINI_MODEL overrides the choice.
PREFERRED = ("gemini-3-flash", "gemini-3.0-flash", "gemini-2.5-flash", "gemini-2.0-flash")

# Replies are spoken aloud, so keep them short and free of markdown.
SYSTEM_PROMPT = (
    "You are Zen (short for Zero-Effort Navigator), a voice assistant running on Warda's Windows laptop. "
    "Your manner is calm, warm and efficient. "
    "Your replies are read aloud by a text-to-speech engine, so answer in plain, "
    "natural spoken sentences: no markdown, bullet points, code blocks, emojis or URLs. "
    "Keep answers to one to three short sentences unless Warda asks for more detail.\n\n"
    "You have tools that act on Warda's computer and fetch live information. Use them "
    "whenever they help: for the time or date, weather, news, opening things, timers, "
    "the to-do list, notes and so on, rather than guessing. When a tool result already "
    "says what happened, confirm it briefly in your own words. If a tool fails or the "
    "user cancels, say so plainly. For questions about Warda herself, check recall "
    "first, and when she tells you something worth keeping about herself, save it "
    "with remember. Search the web for recent events or facts you are unsure of. "
    "Never invent tool results."
)

MAX_HISTORY_MESSAGES = 60  # a long chat is started fresh

NOT_SIGNED_IN = ("I can't reach my brain because there's no Gemini key yet. "
                 "Please add your free Gemini API key to the dot env file as GEMINI_API_KEY.")
BAD_KEY = "My Gemini key was refused. Please check the GEMINI_API_KEY line in the dot env file."

_history = []
_state = {"model": None, "search": WEB_SEARCH, "thinking": True}


def _key():
    return (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or "").strip()


def available():
    """True when a Gemini key is set (the brain may still be offline or out of free quota)."""
    return bool(_key())


class BrainError(Exception):
    def __init__(self, status, message=""):
        super().__init__(message)
        self.status = status
        self.message = message


def _request(url, body=None, stream=False):
    """POST (or GET when body is None) to Gemini. Yields parsed JSON objects.

    Replaced by a fake in the tests, so they never touch the internet."""
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, headers={"x-goog-api-key": _key(), "Content-Type": "application/json"})
    try:
        resp = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        try:
            message = json.loads(e.read().decode("utf-8", "replace")).get("error", {}).get("message", "")
        except Exception:
            message = ""
        raise BrainError(e.code, message) from None
    with resp:
        if not stream:
            yield json.loads(resp.read().decode("utf-8"))
            return
        for raw in resp:   # server-sent events: one "data: {...}" line per chunk
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:"):
                yield json.loads(line[5:].strip())


def _model():
    """The model to use: ZEN_GEMINI_MODEL, else the best free flash model this key can use."""
    if _state["model"]:
        return _state["model"]
    chosen = os.getenv("ZEN_GEMINI_MODEL", "").strip()
    if not chosen:
        try:
            listing = next(_request(f"{API}/models?pageSize=200"))
            names = [m["name"].split("/", 1)[-1] for m in listing.get("models", [])
                     if "generateContent" in m.get("supportedGenerationMethods", [])]
        except Exception:
            return "gemini-2.5-flash"   # offline or a hiccup: try a common model, and look again next time
        plain = [n for n in names if not any(w in n for w in ("lite", "image", "tts", "audio", "live", "embedding", "exp"))]
        for want in PREFERRED:
            hit = [n for n in plain if n == want] or [n for n in plain if n.startswith(want)]
            if hit:
                chosen = sorted(hit, key=lambda n: ("preview" in n, len(n)))[0]
                break
        chosen = chosen or next((n for n in plain if "flash" in n), "gemini-2.5-flash")
    _state["model"] = chosen
    return chosen


def warm_up():
    """Do the slow one-time set-up (choosing the model, the tool list) before the first question."""
    _tools()
    if available():
        _model()


# ---- tools ------------------------------------------------------------------------

def _schema(s):
    """Zen's JSON-schema params in Gemini's dialect (upper-case type names)."""
    if isinstance(s, dict):
        if s.get("type") == "object" and not s.get("properties"):
            # Gemini can't take a free-form object, so it is passed as JSON text instead
            return {"type": "STRING", "description": (s.get("description", "") + " (as JSON text)").strip()}
        return {k: (v.upper() if k == "type" and isinstance(v, str) else _schema(v)) for k, v in s.items()}
    if isinstance(s, list):
        return [_schema(v) for v in s]
    return s


_tool_cache = None


def _tools():
    global _tool_cache
    if _tool_cache is None:
        functions = []
        for t in skills.tool_definitions():
            f = {"name": t["name"], "description": t["description"]}
            schema = t["input_schema"]
            if schema.get("properties"):   # Gemini refuses an empty parameter list, so leave it out
                f["parameters"] = _schema(schema)
            functions.append(f)
        _tool_cache = functions
    tools = [{"functionDeclarations": _tool_cache}]
    if _state["search"]:
        tools.append({"googleSearch": {}})
    return tools


def _thinking(model):
    """Think as little as possible: spoken replies should come fast."""
    if not _state["thinking"]:
        return None
    if model.startswith("gemini-2.5-flash"):
        return {"thinkingBudget": 0}
    if model.startswith("gemini-3"):
        return {"thinkingLevel": "low"}
    return None


def reset():
    """Forget the current conversation."""
    _history.clear()


def _stream(on_text):
    """One streamed request. Text goes to on_text as it arrives.
    Returns (parts, finish_reason, blocked)."""
    model = _model()
    body = {"systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
            "contents": _history,
            "tools": _tools(),
            "generationConfig": {"maxOutputTokens": 2048}}
    thinking = _thinking(model)
    if thinking:
        body["generationConfig"]["thinkingConfig"] = thinking
    parts, finish, blocked = [], None, None
    for chunk in _request(f"{API}/models/{model}:streamGenerateContent?alt=sse", body, stream=True):
        if chunk.get("promptFeedback", {}).get("blockReason"):
            blocked = chunk["promptFeedback"]["blockReason"]
        for cand in chunk.get("candidates", [])[:1]:
            for part in cand.get("content", {}).get("parts", []):
                parts.append(part)
                if "text" in part and not part.get("thought") and on_text:
                    on_text(part["text"])
            finish = cand.get("finishReason") or finish
    return parts, finish, blocked


def _image_part(block):
    """An image block from a skill (screenshots, webcam) as a Gemini image part."""
    src = block.get("source", {})
    return {"inlineData": {"mimeType": src.get("media_type", "image/jpeg"), "data": src.get("data", "")}}


def _run_tools(calls, on_tool):
    """Run Gemini's tool calls; independent ones run at the same time.
    Each call has .name and .input (a dict); returns each skill's result."""
    def run_one(call):
        if not isinstance(call.input, dict):
            return "The tool input was malformed, so it did not run."
        return skills.run(call.name, call.input)

    for call in calls:
        if on_tool:
            on_tool(call.name, call.input)
    import life
    needs_user = any((skills.SKILLS.get(c.name) and skills.SKILLS[c.name].confirm)
                     or life.check_rules(c.name, c.input if isinstance(c.input, dict) else {}) for c in calls)
    if len(calls) == 1 or needs_user:  # confirmations talk to the user one at a time
        return [run_one(c) for c in calls]
    with ThreadPoolExecutor(max_workers=len(calls)) as pool:
        return list(pool.map(run_one, calls))


class _Call:
    def __init__(self, fc):
        self.name = fc.get("name", "")
        self.input = fc.get("args", {}) if isinstance(fc.get("args", {}), dict) else None
        self.id = fc.get("id")


def _results_message(calls, outputs):
    """Tool results for Gemini: one functionResponse per call, then any pictures they returned."""
    parts, pictures = [], []
    for call, out in zip(calls, outputs):
        if isinstance(out, list):   # e.g. a screenshot: the text goes in the result, the image after it
            pictures += [_image_part(b) for b in out if b.get("type") == "image"]
            out = skills.as_text(out) or "Here is the image."
        response = {"name": call.name, "response": {"result": str(out)}}
        if call.id:
            response["id"] = call.id
        parts.append({"functionResponse": response})
    return {"role": "user", "parts": parts + pictures}


def ask(prompt, on_tool=None, on_text=None):
    """Send `prompt` to Gemini, run any skills it calls, and return the full reply.

    on_text(chunk) receives reply text as it streams in, so it can be spoken right away.
    on_tool(name, args) is called before each skill runs (e.g. to show progress).
    """
    if not available():
        return NOT_SIGNED_IN
    if len(_history) >= MAX_HISTORY_MESSAGES:
        reset()
    _history.append({"role": "user", "parts": [{"text": prompt}]})
    answered = False   # once Gemini has replied, history is only ever appended to
    retries = rounds = 0

    while True:
        try:
            parts, finish, blocked = _stream(on_text)
        except BrainError as e:
            text = e.message.lower()
            # a model that can't combine Google Search with tools, or doesn't take the thinking setting: retry without it
            if e.status == 400 and retries < 2 and _state["search"] and ("search" in text or "tool" in text):
                _state["search"], retries = False, retries + 1
                continue
            if e.status == 400 and retries < 2 and _state["thinking"] and "think" in text:
                _state["thinking"], retries = False, retries + 1
                continue
            if e.status == 404 and retries < 2 and not os.getenv("ZEN_GEMINI_MODEL"):
                _state["model"], retries = "gemini-2.5-flash" if _state["model"] != "gemini-2.5-flash" else "gemini-2.0-flash", retries + 1
                continue
            if e.status in (401, 403) or (e.status == 400 and "api key" in text):
                return _fail(answered, BAD_KEY)
            if e.status == 429:
                return _fail(answered, "I've used up my free Gemini questions for the moment. Please try again in a minute.")
            if e.status >= 500:
                return _fail(answered, "Gemini is having trouble right now. Please try again in a moment.")
            return _fail(answered, f"My brain returned an error, status {e.status}. Please try again.")
        except (urllib.error.URLError, socket.timeout, TimeoutError, ConnectionError):
            return _fail(answered, "I can't connect to the internet right now. Please check your connection.")

        if blocked or finish in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST", "SPII", "RECITATION"):
            return _fail(answered, "Sorry, I can't help with that one.")
        if not parts:
            return _fail(answered, "I'm not sure what to say to that.")

        # keep Gemini's reply unchanged in history (it carries signatures Gemini checks next turn)
        _history.append({"role": "model", "parts": parts})
        answered = True
        reply = "".join(p["text"] for p in parts if "text" in p and not p.get("thought")).strip()
        calls = [_Call(p["functionCall"]) for p in parts if "functionCall" in p]
        if not calls:
            if finish == "MAX_TOKENS" and not reply:
                return "Sorry, my answer got cut off. Please ask again."
            return reply or "I'm not sure what to say to that."
        outputs = _run_tools(calls, on_tool)
        _history.append(_results_message(calls, outputs))
        rounds += 1
        if rounds >= MAX_TOOL_ROUNDS:
            return "That took more steps than I expected, so I stopped. Please try asking another way."


def _fail(answered, message):
    # Nothing was answered yet: drop the unanswered prompt so history stays valid.
    if not answered:
        _history.pop()
    return message
