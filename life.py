"""Zen's life and trust tools: things that make it feel like it knows you and can be trusted.

* Prediction ledger: "I predict I'll finish the report by Friday". Zen asks later whether it
  came true and keeps a calibration score (how often you're right, and whether you're over-
  or under-confident).
* Rulebook: plain-word rules ("never message my boss without asking") that Zen checks before
  every single action, whether a command or a tool the AI chose.
* Forget ritual: "forget that" really deletes the memory (and spoken copies of it); the star
  dissolves in the memory palace.
* Incognito: while it's on, nothing is saved and the conversation is dropped afterwards.
* Time capsules: messages to your future self that open on an event ("when I get my first
  salary", "if I mention quitting again") or a date.
* People memory: notes about people; next time you mention them, Zen reminds you gently.
* Anniversaries: "Three months ago today you told me...", "100 days together".
* Interrupt budget: Zen may only interrupt you N times a day on its own initiative; the rest
  waits until you ask "what did I miss?".
* Why did you say that: every answer keeps a trace of which route, tools, memories and rules
  shaped it.

Everything is stored as small JSON files in Zen's data folder, offline and free.
"""

import datetime
import math
import re
import threading
import time

import skills
from skills import skill, publish, _load_json, _save_json

STOP = set("""a an the i me my mine you your it its is am are was were be been to of in on at for and or
but if when once so that this with about from by as do does did not no yes again ever just get got
gets getting will would shall should can could may might im i'm ill i'll ive i've ever really very
up out over then than""".split())


def _today():
    return datetime.date.today()


def _words(text):
    return [w for w in re.findall(r"[a-z0-9']+", str(text).lower())]


def _stem(word):
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            return word[: -len(suffix)]
    return word


def _keywords(text):
    return [_stem(w) for w in _words(text) if w not in STOP and len(w) > 1]


def _state():
    return _load_json("life.json", {})


def _save_state(state):
    _save_json("life.json", state)


# --------------------------------------------------------------------------
# Dates in plain words
# --------------------------------------------------------------------------

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august",
          "september", "october", "november", "december"]
_NUM = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
        "nine": 9, "ten": 10, "a": 1, "an": 1, "a couple of": 2, "a few": 3}


def parse_when(text, today=None):
    """A date from words like 'friday', 'tomorrow', 'in 3 days', '20 december', 'end of the month'.

    Returns (date, matched_text) or (None, "").
    """
    today = today or _today()
    t = str(text).lower()
    patterns = [
        (r"\btoday\b|\btonight\b|\bthis evening\b", lambda m: today),
        (r"\btomorrow\b", lambda m: today + datetime.timedelta(days=1)),
        (r"\bday after tomorrow\b", lambda m: today + datetime.timedelta(days=2)),
        (r"\bnext week\b", lambda m: today + datetime.timedelta(days=7)),
        (r"\bnext month\b", lambda m: _add_months(today, 1)),
        (r"\bnext year\b", lambda m: today.replace(year=today.year + 1, day=min(today.day, 28))),
        (r"\b(?:the )?end of (?:the |this )?week\b", lambda m: today + datetime.timedelta(days=(6 - today.weekday()) or 7)),
        (r"\b(?:the )?end of (?:the |this )?month\b", lambda m: _add_months(today.replace(day=1), 1) - datetime.timedelta(days=1)),
        (r"\b(?:the )?end of (?:the |this )?year\b", lambda m: datetime.date(today.year, 12, 31)),
        (r"\bin (\d+|one|two|three|four|five|six|seven|eight|nine|ten|a|an|a couple of|a few) (day|week|month|year)s?\b", _in_amount),
        (r"\b(\d{4})-(\d\d)-(\d\d)\b", lambda m: datetime.date(int(m[1]), int(m[2]), int(m[3]))),
        (r"\b(\d{1,2})(?:st|nd|rd|th)? (?:of )?(" + "|".join(MONTHS) + r"|" + "|".join(m[:3] for m in MONTHS) + r")\b(?: (\d{4}))?", _day_month),
        (r"\b(" + "|".join(MONTHS) + r"|" + "|".join(m[:3] for m in MONTHS) + r") (\d{1,2})(?:st|nd|rd|th)?\b(?:,? (\d{4}))?", _month_day),
        (r"\b(?:next |this |on )?(" + "|".join(WEEKDAYS) + r")\b", _weekday),
    ]
    for pattern, make in patterns:
        m = re.search(pattern, t)
        if m:
            try:
                return make(_Match(m, today)), m.group(0)
            except ValueError:  # e.g. 31 February
                continue
    return None, ""


class _Match:
    """A regex match that also knows today's date, for the helpers below."""

    def __init__(self, m, today):
        self.m, self.today = m, today

    def __getitem__(self, i):
        return self.m.group(i)

    def group(self, i):
        return self.m.group(i)


def _add_months(d, n):
    month = d.month - 1 + n
    year = d.year + month // 12
    month = month % 12 + 1
    days = [31, 29 if year % 4 == 0 and (year % 100 or year % 400 == 0) else 28, 31, 30, 31, 30,
            31, 31, 30, 31, 30, 31][month - 1]
    return datetime.date(year, month, min(d.day, days))


def _in_amount(m):
    raw = m[1]
    n = int(raw) if raw.isdigit() else _NUM.get(raw, 1)
    unit = m[2]
    if unit == "day":
        return m.today + datetime.timedelta(days=n)
    if unit == "week":
        return m.today + datetime.timedelta(weeks=n)
    if unit == "month":
        return _add_months(m.today, n)
    return _add_months(m.today, 12 * n)


def _month_index(name):
    return next(i for i, full in enumerate(MONTHS) if full.startswith(name[:3])) + 1


def _future(today, month, day, year=None):
    d = datetime.date(int(year) if year else today.year, month, day)
    if not year and d < today:
        d = d.replace(year=today.year + 1)
    return d


def _day_month(m):
    return _future(m.today, _month_index(m[2]), int(m[1]), m[3])


def _month_day(m):
    return _future(m.today, _month_index(m[1]), int(m[2]), m[3])


def _weekday(m):
    ahead = (WEEKDAYS.index(m[1]) - m.today.weekday()) % 7
    if ahead == 0 and "next" in m.group(0):
        ahead = 7
    return m.today + datetime.timedelta(days=ahead)


def _say_date(d):
    days = (d - _today()).days
    if days == 0:
        return "today"
    if days == 1:
        return "tomorrow"
    if 1 < days < 7:
        return f"on {d:%A}"
    return f"on {d.day} {d:%B}" + (f" {d.year}" if d.year != _today().year else "")


# --------------------------------------------------------------------------
# Interrupt budget and pending questions
# --------------------------------------------------------------------------

DEFAULT_BUDGET = 5
_lock = threading.RLock()
_quiet = {"on": False}  # work mode: hold back everything that isn't urgent


def budget_status():
    state = _state()
    budget = int(state.get("budget", DEFAULT_BUDGET))
    spent = state.get("spent", {})
    used = spent.get("count", 0) if spent.get("date") == _today().isoformat() else 0
    return {"budget": budget, "used": min(used, budget), "held": len(state.get("held", [])), "quiet": _quiet["on"]}


def interrupt(message, title="ZEN", urgent=False):
    """Interrupt the user, if today's budget allows. Otherwise keep it for 'what did I miss'.

    Returns True when it was delivered now.
    """
    with _lock:
        state = _state()
        status = budget_status()
        if not urgent and (_quiet["on"] or status["used"] >= status["budget"]):
            held = state.get("held", [])
            held.append({"message": message, "title": title, "at": datetime.datetime.now().strftime("%H:%M")})
            state["held"] = held[-30:]
            _save_state(state)
            publish("budget", budget_status())
            return False
        if not urgent:
            state["spent"] = {"date": _today().isoformat(), "count": status["used"] + 1}
            _save_state(state)
    skills.notify(message)
    publish("budget", budget_status())
    return True


@skill("Set how many times a day Zen may interrupt you on its own initiative (reminders you set always come through).",
       {"count": {"type": "integer", "description": "Interruptions allowed per day, e.g. 5. 0 means never."}},
       required=["count"])
def set_interrupt_budget(count):
    n = max(0, min(50, int(skills._number(count, DEFAULT_BUDGET))))
    state = _state()
    state["budget"] = n
    _save_state(state)
    publish("budget", budget_status())
    if n == 0:
        return "Okay, I won't interrupt you on my own at all. Ask me what you missed whenever you like."
    return f"Okay, I'll interrupt you at most {n} time{'s' * (n != 1)} a day, and save the rest for when you ask."


@skill("Tell the user what Zen held back instead of interrupting them (because of the interrupt budget or work mode).")
def what_did_i_miss():
    state = _state()
    held = state.get("held", [])
    state["held"] = []
    _save_state(state)
    publish("budget", budget_status())
    if not held:
        return "Nothing, you're all caught up."
    lines = [f"At {h['at']}: {h['message']}" for h in held[-6:]]
    more = f" And {len(held) - 6} older ones." if len(held) > 6 else ""
    return f"I held back {len(held)} thing{'s' * (len(held) != 1)}. " + " ".join(lines) + more


@skill("Turn quiet mode on or off: while it's on, Zen holds back everything that isn't urgent.",
       {"on": {"type": "boolean", "description": "true to go quiet, false to allow interruptions again."}},
       required=["on"])
def quiet_mode(on):
    _quiet["on"] = str(on).lower() not in ("false", "off", "0", "no")
    publish("budget", budget_status())
    return ("Quiet mode is on. I'll hold back anything that isn't urgent." if _quiet["on"]
            else "Quiet mode is off." + (" Say 'what did I miss' to hear what I held back." if budget_status()["held"] else ""))


_pending = {"kind": None, "id": None, "until": 0}


def _ask_later(kind, ident):
    _pending.update(kind=kind, id=ident, until=time.time() + 15 * 60)


YES = {"yes", "yeah", "yep", "yup", "it did", "i did", "sure", "true", "correct", "it came true", "done", "i did it"}
NO = {"no", "nope", "nah", "it didn't", "i didn't", "not really", "false", "didn't", "it did not", "i did not"}


def answer_pending(text):
    """If Zen just asked a yes/no question (e.g. 'did your prediction come true?'), handle the answer."""
    if not _pending["kind"] or time.time() > _pending["until"]:
        return None
    t = re.sub(r"[^a-z' ]", "", str(text).lower()).strip()
    verdict = True if t in YES or t.startswith(("yes", "yeah", "yep")) else False if t in NO or t.startswith(("no ", "nope", "nah")) or t == "no" else None
    if verdict is None:
        return None
    kind, ident = _pending["kind"], _pending["id"]
    _pending.update(kind=None, id=None, until=0)
    if kind == "prediction":
        return resolve_prediction(ident, verdict)
    return None


# --------------------------------------------------------------------------
# Prediction ledger
# --------------------------------------------------------------------------

def _predictions():
    return _load_json("predictions.json", [])


@skill("Record a prediction the user makes about themselves or the world, e.g. 'I'll finish the report by Friday'. "
       "Zen asks later whether it came true and keeps a calibration score.",
       {"claim": {"type": "string", "description": "The prediction, in the user's words."},
        "by": {"type": "string", "description": "Optional: when it should be true by, e.g. 'friday', '20 december'."},
        "confidence": {"type": "integer", "description": "Optional: how sure the user is, 0 to 100."}},
       required=["claim"])
def predict(claim, by="", confidence=None):
    if private():
        return "I'm in incognito, so I won't record that prediction."
    claim = str(claim).strip().rstrip(".")
    conf = None
    m = re.search(r"\b(\d{1,3})\s*(?:%|percent)(?: sure| confident)?\b", claim, re.I)
    if confidence not in (None, ""):
        conf = max(0, min(100, int(skills._number(confidence, 100))))
    elif m:
        conf = max(0, min(100, int(m[1])))
        claim = re.sub(r",?\s*(?:i'?m )?\b\d{1,3}\s*(?:%|percent)(?: sure| confident)?\b(?: that)?,?\s*", " ", claim, flags=re.I).strip()
    due, said = parse_when(by or claim)
    if not due:
        due = _today() + datetime.timedelta(days=7)  # no date given: check in a week
    items = _predictions()
    ident = max((p["id"] for p in items), default=0) + 1
    items.append({"id": ident, "claim": claim, "made": _today().isoformat(), "due": due.isoformat(),
                  "confidence": conf, "outcome": None})
    _save_json("predictions.json", items)
    publish("ledger", ledger_status())
    sure = f" at {conf}% confidence" if conf is not None else ""
    return f"Noted in your prediction ledger{sure}. I'll ask you {_say_date(due)} whether it came true."


def _find_prediction(which, items, open_only=True):
    pool = [p for p in items if p["outcome"] is None] if open_only else items
    if not pool:
        return None
    w = str(which).strip().lower()
    if w in ("", "last", "latest", "it", "that"):
        return pool[-1]
    if w.isdigit():
        return next((p for p in pool if p["id"] == int(w)), None)
    words = set(_keywords(w))
    best = max(pool, key=lambda p: len(words & set(_keywords(p["claim"]))))
    return best if words & set(_keywords(best["claim"])) else None


@skill("Mark one of the user's predictions as having come true or not.",
       {"which": {"type": "string", "description": "Number or words from the prediction; empty for the latest."},
        "came_true": {"type": "boolean", "description": "true if it came true."}},
       required=["came_true"])
def resolve_prediction(which="", came_true=True):
    items = _predictions()
    p = _find_prediction(which, items)
    if not p:
        return "I couldn't find an open prediction like that."
    p["outcome"] = str(came_true).lower() not in ("false", "no", "0", "off")
    p["resolved"] = _today().isoformat()
    _save_json("predictions.json", items)
    publish("ledger", ledger_status())
    score = ledger_status()
    tail = f" Your calibration score is now {score['score']}%." if score["score"] is not None else ""
    return ("Nice, that one came true." if p["outcome"] else "Okay, noted that it didn't happen.") + tail


def ledger_status():
    items = _predictions()
    done = [p for p in items if p["outcome"] is not None]
    hits = sum(1 for p in done if p["outcome"])
    # Calibration: how close the stated confidence was to what happened (100 = perfect).
    # A prediction made without a confidence counts as "I'm sure" (100%).
    error = [abs((p["confidence"] if p["confidence"] is not None else 100) / 100 - (1 if p["outcome"] else 0)) for p in done]
    score = round(100 * (1 - sum(error) / len(error))) if error else None
    return {"open": len(items) - len(done), "resolved": len(done), "hits": hits, "score": score}


@skill("Show the user's prediction ledger: open predictions, how many came true, and their calibration score.")
def prediction_ledger():
    items = _predictions()
    s = ledger_status()
    if not items:
        return "Your prediction ledger is empty. Say something like 'I predict I'll finish my assignment by Friday'."
    parts = []
    if s["resolved"]:
        parts.append(f"{s['hits']} of your {s['resolved']} resolved predictions came true, a calibration score of {s['score']}%.")
        stated = [p for p in items if p["outcome"] is not None and p["confidence"] is not None]
        if len(stated) >= 3:
            avg_conf = sum(p["confidence"] for p in stated) / len(stated)
            hit_rate = 100 * sum(p["outcome"] for p in stated) / len(stated)
            if avg_conf - hit_rate > 12:
                parts.append(f"You tend to be overconfident: you say {avg_conf:.0f}% sure but you're right {hit_rate:.0f}% of the time.")
            elif hit_rate - avg_conf > 12:
                parts.append(f"You're underconfident: you say {avg_conf:.0f}% sure but you're right {hit_rate:.0f}% of the time.")
    open_items = [p for p in items if p["outcome"] is None]
    if open_items:
        nxt = sorted(open_items, key=lambda p: p["due"])[0]
        parts.append(f"{len(open_items)} still open. Next due: {nxt['claim']}, "
                     f"{_say_date(datetime.date.fromisoformat(nxt['due']))}.")
    return " ".join(parts)


def _due_predictions():
    today = _today().isoformat()
    return [p for p in _predictions() if p["outcome"] is None and p["due"] <= today and p.get("asked") != today]


# --------------------------------------------------------------------------
# Rulebook
# --------------------------------------------------------------------------

ACTIONS = {  # rule word -> words that show up in matching skills
    "message": ["whatsapp", "message", "send", "email", "mail", "text", "dm"],
    "power": ["power", "shutdown", "shut", "restart", "sleep", "sign out", "log off"],
    "delete": ["delete", "clear", "empty", "remove", "forget", "cancel"],
    "spend": ["spend", "buy", "pay", "purchase", "order", "price"],
    "open": ["open", "launch", "start"],
    "close": ["close", "kill", "quit"],
    "post": ["post", "instagram", "tweet", "upload", "share"],
    "type": ["type", "keyboard"],
    "screen": ["screen", "screenshot"],
    "camera": ["camera", "webcam", "photo"],
}
GENERIC = {_stem(w) for w in """anything something things stuff anyone anybody people everyone app apps application
applications program programs software message messages email emails mail text texts file files folder folders
computer laptop pc machine system window windows website websites site sites tab tabs down off up any all every
thing""".split()}
RULE_WORDS = set("never always don't dont do not without asking ask me first before check with confirm "
                 "permission okay ok must should only allowed allow let".split())


def _action_of(word):
    w = word.lower()
    for action, synonyms in ACTIONS.items():
        if w == action or any(w == s or w.startswith(s) for s in synonyms):
            return action
    return None


def _parse_rule(text):
    t = str(text).strip().rstrip(".")
    low = t.lower()
    kind = "ask" if re.search(r"without (?:asking|checking|permission)|ask (?:me )?(?:first|before)|check with me|confirm", low) else "never"
    limit = None
    m = re.search(r"(?:over|more than|above|exceed(?:ing)?)\s*(?:rs\.?|pkr|\$|£|€)?\s*([\d,]+)", low)
    if m and re.search(r"spend|pay|buy|purchase|cost", low):
        kind, limit = "limit", float(m[1].replace(",", ""))
    words = [w for w in _words(low) if w not in RULE_WORDS and w not in STOP and not w.isdigit() and w not in ("rs", "pkr", "rupees", "dollars")]
    action = next((a for a in (_action_of(w) for w in words) if a), None)
    objects = [w for w in words if _action_of(w) is None]
    if limit is not None:
        action, objects = "spend", []
    return {"text": t, "kind": kind, "action": action, "objects": objects, "limit": limit}


def _rules():
    return _load_json("rules.json", [])


@skill("Add a rule to Zen's rulebook, in plain words, e.g. 'never message my boss without asking' or "
       "'don't spend over 1000 rupees'. Zen checks every action against these rules.",
       {"rule": {"type": "string", "description": "The rule in the user's words."}}, required=["rule"])
def add_rule(rule):
    parsed = _parse_rule(rule)
    if not parsed["action"] and not parsed["objects"]:
        return "I couldn't tell what that rule is about. Try something like 'never send messages without asking'."
    rules = _rules()
    rules.append({**parsed, "added": _today().isoformat()})
    _save_json("rules.json", rules)
    publish("rules", rule_list())
    how = {"ask": "I'll always ask you first", "never": "I'll refuse", "limit": "I'll stop anything over that amount"}[parsed["kind"]]
    return f"Added to your rulebook: {parsed['text']}. {how} when it applies."


@skill("Read out the rules in Zen's rulebook.")
def list_rules():
    rules = _rules()
    if not rules:
        return "Your rulebook is empty. Add one like 'never message my boss without asking'."
    return f"You have {len(rules)} rule{'s' * (len(rules) != 1)}: " + " ".join(f"{i}. {r['text']}." for i, r in enumerate(rules, 1))


@skill("Remove a rule from Zen's rulebook, by its number or words from it.",
       {"which": {"type": "string", "description": "Rule number or words from it."}}, required=["which"])
def remove_rule(which):
    rules = _rules()
    w = str(which).strip().lower()
    idx = int(w) - 1 if w.isdigit() else next((i for i, r in enumerate(rules) if w in r["text"].lower()), -1)
    if not 0 <= idx < len(rules):
        return "I couldn't find that rule."
    gone = rules.pop(idx)
    _save_json("rules.json", rules)
    publish("rules", rule_list())
    return f"Removed the rule: {gone['text']}."


def rule_list():
    return [{"text": r["text"], "kind": r["kind"]} for r in _rules()]


EXEMPT = {"add_rule", "list_rules", "remove_rule", "why_did_you_say_that", "get_time_and_date", "capabilities"}


def check_rules(skill_name, args):
    """The first rule that applies to this action, as (kind, rule text), or None."""
    if skill_name in EXEMPT:
        return None
    s = skills.SKILLS.get(skill_name)
    skill_words = " ".join([skill_name.replace("_", " "), s.description if s else ""]).lower()
    arg_text = " ".join(str(v) for v in (args or {}).values()).lower()
    for r in _rules():
        if r["action"]:
            name_words = _words(skill_name.replace("_", " "))
            if not any(_action_of(w) == r["action"] for w in name_words):
                # fall back to the description only for its first few words (what the skill does)
                lead = _words(s.description if s else "")[:4]
                if not any(_action_of(w) == r["action"] for w in lead):
                    continue
        if r["kind"] == "limit":
            amounts = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", arg_text)]
            if not amounts or max(amounts) <= r["limit"]:
                continue
            return ("never", r["text"])
        objects = [o for o in r["objects"] if _stem(o) not in GENERIC]   # "never close apps" means any app
        if objects and not any(o in arg_text or (not r["action"] and o in skill_words) for o in objects):
            continue
        return (r["kind"], r["text"])
    return None


# --------------------------------------------------------------------------
# Why did you say that: a trace of every answer
# --------------------------------------------------------------------------

_traces = []          # finished and current traces, newest last
_trace_lock = threading.Lock()


def trace_begin(query, route):
    with _trace_lock:
        _traces.append({"query": str(query), "route": route, "tools": [], "memories": [], "rules": [], "reply": []})
        del _traces[:-6]


def trace(kind, item):
    with _trace_lock:
        if _traces and item not in _traces[-1][kind]:
            _traces[-1][kind].append(item)


def trace_reply(text):
    with _trace_lock:
        if _traces:
            _traces[-1]["reply"].append(str(text))


@skill("Explain why Zen gave its previous answer: which route, tools, memories and rules shaped it.")
def why_did_you_say_that():
    with _trace_lock:
        previous = _traces[-2] if len(_traces) >= 2 else None
        previous = dict(previous) if previous else None
    if not previous:
        return "There's no earlier answer to explain yet."
    import mind
    texts = {m["id"]: m["text"] for m in mind.memories()}
    parts = [f"You asked: {previous['query']}."]
    if previous["route"] == "instant":
        parts.append("I matched it to one of my built-in skills instantly, without asking my AI brain.")
    else:
        parts.append("I sent it to Gemini, my reasoning brain.")
    if previous["tools"]:
        parts.append("I used " + ", ".join(t.replace("_", " ") for t in previous["tools"]) + ".")
    used = [texts[i] for i in previous["memories"] if i in texts]
    if used:
        parts.append(f"I drew on {len(used)} memor{'y' if len(used) == 1 else 'ies'}: " + "; ".join(used[:3]) + ".")
    if previous["rules"]:
        parts.append("Your rulebook was checked: " + "; ".join(previous["rules"]) + ".")
    if not previous["tools"] and not used and previous["route"] != "instant":
        parts.append("No tools or memories were involved, it came from Gemini's own knowledge.")
    publish("why", {"query": previous["query"], "route": previous["route"], "tools": previous["tools"],
                    "memories": [{"id": i, "text": texts.get(i, "")} for i in previous["memories"]],
                    "rules": previous["rules"], "reply": " ".join(previous["reply"])[:240]})
    return " ".join(parts)


# --------------------------------------------------------------------------
# Incognito
# --------------------------------------------------------------------------

_private = {"on": False}


def private():
    return _private["on"]


@skill("Turn incognito mode on or off. While it's on Zen saves nothing (no memories, notes, predictions or "
       "history) and forgets the conversation when it ends.",
       {"on": {"type": "boolean", "description": "true to start incognito, false to end it."}}, required=["on"])
def incognito(on):
    on = str(on).lower() not in ("false", "off", "0", "no", "stop", "end")
    was = _private["on"]
    _private["on"] = on
    try:
        import voice
        voice.PRIVATE = on   # no cached audio of anything said inside the bubble
    except Exception:
        pass
    publish("incognito", on)
    if on:
        return "Incognito is on. Nothing you say now will be remembered." if not was else "Incognito is already on."
    if not was:
        return "Incognito wasn't on."
    try:
        import brain
        brain.reset()  # the conversation inside the bubble is gone too
    except Exception:
        pass
    return "Incognito is off. Everything from inside the bubble is gone."


# --------------------------------------------------------------------------
# Forget ritual
# --------------------------------------------------------------------------

def remembered(fact):
    """Called by skills.remember: keep the last fact (for 'forget that') and file notes about people."""
    state = _state()
    state["last_remembered"] = fact
    _save_state(state)
    person = _person_in(fact)
    if person:
        _add_person_note(person, fact)


def forgetting(text):
    """Called by skills.forget before deleting: resolve 'that', light up the stars, purge spoken copies."""
    t = str(text).strip()
    if t.lower() in ("that", "this", "it", "what i just said", "the last thing", "that last thing", "last"):
        t = _state().get("last_remembered", "")
    if not t:
        return t
    import mind
    ids = [m["id"] for m in mind.memories() if t.lower() in m["text"].lower()]
    if ids:
        publish("memory_forgotten", ids)
    _purge_voice_cache(t)
    _forget_people_notes(t)
    return t


def _purge_voice_cache(text):
    try:
        import voice
        voice.forget_phrases(text)
    except Exception:
        pass


# --------------------------------------------------------------------------
# Time capsules
# --------------------------------------------------------------------------

def _capsules():
    return _load_json("capsules.json", [])


@skill("Seal a time capsule: a message to the user's future self that opens on an event "
       "('when I get my first salary', 'if I mention quitting again') or on a date ('on 1 January').",
       {"message": {"type": "string", "description": "The message to the future."},
        "condition": {"type": "string", "description": "When it should open: an event or a date."}},
       required=["message", "condition"])
def seal_capsule(message, condition):
    if private():
        return "I'm in incognito, so I can't keep a time capsule right now."
    cond = str(condition).strip().rstrip(".")
    event = re.match(r"^(?:when|if|once|after|the day)\b", cond.lower())
    due = None if event else parse_when(cond)[0]   # "when I get my first salary" is an event, "on 1 January" a date
    talk = r"\b(?:mention(?:s|ed)?|say(?:s)?|said|talk(?:ing)? about|tell you|bring up|ask about)\b"   # "if I mention quitting": the event is quitting
    keywords = [] if due else _keywords(re.sub(talk, " ", re.sub(r"^(?:when|if|once|after|the day)\s+", "", cond.lower())))
    if not due and not keywords:
        return "I need to know when it should open, like 'when I get my first salary' or 'on 1 January'."
    items = _capsules()
    items.append({"message": str(message).strip(), "condition": cond, "date": due.isoformat() if due else None,
                  "keywords": keywords, "sealed": _today().isoformat(), "sealed_at": time.time(), "opened": None})
    _save_json("capsules.json", items)
    publish("capsules", capsule_status())
    when = _say_date(due) if due else cond
    return f"Your time capsule is sealed. It will open {when}."


def capsule_status():
    items = _capsules()
    return {"sealed": sum(1 for c in items if not c["opened"]), "opened": sum(1 for c in items if c["opened"])}


@skill("Say how many time capsules are sealed (without revealing what's inside).")
def list_capsules():
    s = capsule_status()
    if not s["sealed"]:
        return "You have no sealed time capsules." + (f" {s['opened']} have already opened." if s["opened"] else "")
    conds = [c["condition"] for c in _capsules() if not c["opened"]]
    return (f"You have {s['sealed']} sealed time capsule{'s' * (s['sealed'] != 1)}, waiting for: "
            + "; ".join(conds) + ". I won't tell you what's inside.")


def _open_capsule(c, items):
    c["opened"] = _today().isoformat()
    _save_json("capsules.json", items)
    sealed = datetime.date.fromisoformat(c["sealed"])
    ago = (_today() - sealed).days
    when = "today" if ago == 0 else f"{ago} day{'s' * (ago != 1)} ago"
    text = f"A time capsule just opened. You wrote this {when}, for '{c['condition']}': {c['message']}"
    publish("capsule_opened", {"message": c["message"], "condition": c["condition"], "sealed": c["sealed"]})
    publish("capsules", capsule_status())
    return text


def _matches(keywords, text):
    said = set(_keywords(text))
    if not keywords:
        return False
    hits = sum(1 for k in keywords if any(s.startswith(k[:5]) or k.startswith(s[:5]) for s in said if len(s) >= 3))
    return hits >= max(1, math.ceil(0.6 * len(keywords)))


# --------------------------------------------------------------------------
# People memory
# --------------------------------------------------------------------------

NOT_NAMES = {"I", "My", "The", "Zen", "Warda", "She", "He", "They", "We", "It", "This", "That", "Today",
             "Tomorrow", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday",
             "January", "February", "March", "April", "May", "June", "July", "August", "September",
             "October", "November", "December", "Our", "Your", "Her", "His", "Their", "A", "An", "If", "When"}


def _people():
    return _load_json("people.json", {})


def _known_names():
    names = set(_people())
    names.update(n.lower() for n in _load_json("contacts.json", {}))
    return names


def _person_in(fact):
    m = re.match(r"^\s*([A-Z][a-z]{1,20})(?:'s\b|\s+(?:is|was|has|had|likes|loves|hates|got|said|wants|needs|lives|works|studies)\b)", str(fact))
    if m and m[1] not in NOT_NAMES:
        return m[1].lower()
    low = str(fact).lower()
    return next((n for n in _known_names() if re.search(rf"\b{re.escape(n)}\b", low)), None)


def _add_person_note(person, note):
    people = _people()
    people.setdefault(person.lower(), []).append({"note": str(note).strip().rstrip("."), "saved": _today().isoformat(), "nudged": None})
    _save_json("people.json", people)


def _forget_people_notes(text):
    people = _people()
    changed = False
    for name in list(people):
        keep = [n for n in people[name] if text.lower() not in n["note"].lower()]
        if len(keep) != len(people[name]):
            changed = True
            if keep:
                people[name] = keep
            else:
                del people[name]
    if changed:
        _save_json("people.json", people)


@skill("Keep a private note about a person the user knows, e.g. 'Ali's sister was in hospital'. Next time the "
       "user mentions them, Zen reminds them gently.",
       {"person": {"type": "string", "description": "The person's first name."},
        "note": {"type": "string", "description": "The note."}}, required=["person", "note"])
def note_person(person, note):
    if private():
        return "I'm in incognito, so I won't keep that."
    name = str(person).strip().split()[0].lower()
    _add_person_note(name, note)
    return f"Noted about {name.title()}. I'll bring it up next time you mention them."


@skill("Tell the user what Zen knows about a person (from people notes and memories).",
       {"person": {"type": "string", "description": "The person's first name."}}, required=["person"])
def about_person(person):
    name = str(person).strip().split()[0].lower()
    notes = [n["note"] for n in _people().get(name, [])]
    facts = [m["fact"] for m in _load_json("memory.json", []) if re.search(rf"\b{re.escape(name)}\b", m["fact"].lower())]
    everything = list(dict.fromkeys(notes + facts))
    if not everything:
        return f"I don't have any notes about {name.title()} yet."
    return f"About {name.title()}: " + " ".join(x.rstrip(".") + "." for x in everything)


def known_person(name):
    return str(name).strip().lower() in _known_names() or any(
        re.search(rf"\b{re.escape(str(name).strip().lower())}\b", m["fact"].lower()) for m in _load_json("memory.json", []))


def _people_nudges(text):
    low = str(text).lower()
    people = _people()
    out = []
    today = _today()
    changed = False
    for name, notes in people.items():
        if not re.search(rf"\b{re.escape(name)}\b", low):
            continue
        fresh = [n for n in notes if not n["nudged"] or (today - datetime.date.fromisoformat(n["nudged"])).days >= 3]
        if not fresh:
            continue
        note = fresh[-1]
        note["nudged"] = today.isoformat()
        changed = True
        out.append(f"By the way, you once told me: {note['note']}. You might want to ask {name.title()} about that.")
    if changed:
        _save_json("people.json", people)
    return out


# --------------------------------------------------------------------------
# Anniversaries
# --------------------------------------------------------------------------

def _months_between(a, b):
    return (b.year - a.year) * 12 + b.month - a.month


def anniversaries(today=None):
    """Meaningful dates today: memories from N months/years ago and how long Zen has known you."""
    today = today or _today()
    state = _state()
    found = []
    first = state.get("first_seen")
    if first:
        days = (today - datetime.date.fromisoformat(first)).days
        names = {7: "one week", 30: "one month", 100: "100 days", 182: "six months", 365: "one year",
                 500: "500 days", 730: "two years", 1000: "1000 days"}
        if days in names:
            found.append(f"It's been {names[days]} since we started working together.")
    for m in _load_json("memory.json", []):
        try:
            saved = datetime.date.fromisoformat(m.get("saved", ""))
        except ValueError:
            continue
        months = _months_between(saved, today)
        if saved.day == today.day and months in (1, 3, 6, 12, 24, 36):
            span = {1: "One month", 3: "Three months", 6: "Six months", 12: "One year", 24: "Two years", 36: "Three years"}[months]
            found.append(f"{span} ago today, you told me that {m['fact'].rstrip('.')}.")
    grown = _load_json("garden.json", {}).get("grown", 0)
    for milestone in (10, 25, 50, 100, 250, 500):
        if grown >= milestone and milestone not in state.get("garden_milestones", []):
            found.append(f"You've finished {milestone} tasks with me. Your focus garden is really growing.")
            state.setdefault("garden_milestones", []).append(milestone)
            _save_state(state)
            break
    return found


# --------------------------------------------------------------------------
# Hooks the main loop calls
# --------------------------------------------------------------------------

def capsules_opened_by(text):
    """Time capsules that what the user just said opens. Checked first, before Zen answers."""
    if private():
        return []
    out = []
    items = _capsules()
    for c in items:
        just_sealed = c["condition"].lower() in str(text).lower() or time.time() - c.get("sealed_at", 0) < 10
        if not c["opened"] and not c["date"] and not just_sealed and _matches(c["keywords"], text):
            out.append(_open_capsule(c, items))
    return out


def after_user_said(text):
    """Things to say after answering: capsules that open, then people to ask about."""
    if private():
        return []
    return capsules_opened_by(text) + _people_nudges(text)


def tick():
    """Once a minute: dated capsules, due predictions and anniversaries (once a day)."""
    state = _state()
    today = _today().isoformat()
    if not state.get("first_seen"):
        state["first_seen"] = today
        _save_state(state)
    items = _capsules()
    for c in items:
        if not c["opened"] and c["date"] and c["date"] <= today:
            message = _open_capsule(c, items)
            interrupt(message, "TIME CAPSULE", urgent=True)   # the user asked for it to open then
    if state.get("anniversary_day") != today:
        state = _state()
        state["anniversary_day"] = today
        _save_state(state)
        for line in anniversaries():
            publish("anniversary", line)
            interrupt(line, "ANNIVERSARY")
    due = _due_predictions()
    if due and not _pending["kind"]:
        p = due[0]
        items = _predictions()
        for q in items:
            if q["id"] == p["id"]:
                q["asked"] = today
        _save_json("predictions.json", items)
        if interrupt(f"You predicted: {p['claim']}. Did it come true? Just say yes or no.", "PREDICTION"):
            _ask_later("prediction", p["id"])


_ticker = {"thread": None}


def start():
    """Start the once-a-minute check (call once when Zen starts)."""
    if _ticker["thread"]:
        return

    def loop():
        while True:
            try:
                tick()
            except Exception as e:
                print(f"(life tick failed: {e})")
            time.sleep(60)

    _ticker["thread"] = threading.Thread(target=loop, daemon=True, name="life")
    _ticker["thread"].start()


def status():
    """Everything the frontend shows about life tools, in one message."""
    return {"budget": budget_status(), "ledger": ledger_status(), "rules": rule_list(),
            "capsules": capsule_status(), "incognito": private()}
