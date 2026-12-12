"""Zen's brain: Claude answers questions and uses Zen's skills as tools.

Every skill in skills.py is offered to Claude as a tool, so a request like
"remind me to call Ammi when it's 5 o'clock" or "is it colder in Lahore than
Karachi?" makes Claude call the right skills, then answer in one or two
spoken sentences. Claude can also search the web for up-to-date facts.

Credentials are read automatically by the SDK: run `ant auth login` once,
or set ANTHROPIC_API_KEY in your .env file.
"""

import os
from concurrent.futures import ThreadPoolExecutor

import anthropic

import skills

MODEL = os.getenv("ZEN_MODEL", "claude-opus-5-5")
WEB_SEARCH = os.getenv("ZEN_WEB_SEARCH", "on").lower() not in ("off", "0", "false", "no")
MAX_TOOL_ROUNDS = 8  # stop a runaway chain of tool calls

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

# A long chat is started fresh rather than trimmed, so the history sent to the
# API is never edited (Claude Opus 5.5 checks that replayed history is unchanged).
MAX_HISTORY_MESSAGES = 60

_client = None
_history = []


NOT_SIGNED_IN = ("I can't reach my brain because I'm not signed in to Claude yet. "
                 "Please run ant auth login, or add your Anthropic API key to the dot env file.")


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def warm_up():
    """Do the slow one-time set-up (client, tool list) before the first question."""
    _get_client()
    _tools()


_tool_cache = None


def _tools():
    global _tool_cache
    if _tool_cache is None:  # built once, so the request prefix stays identical and cacheable
        # Tool inputs stream as they're generated; skills.run checks them before anything runs.
        _tool_cache = [{**t, "eager_input_streaming": True} for t in skills.tool_definitions()]
        if WEB_SEARCH:
            _tool_cache.append({"type": "web_search_20260209", "name": "web_search", "max_uses": 3})
    return _tool_cache


def reset():
    """Forget the current conversation."""
    _history.clear()


def _stream(on_text):
    """One streamed request: text goes to on_text as it arrives; returns the final message."""
    with _get_client().beta.messages.stream(
        model=MODEL,
        max_tokens=4096,
        system=SYSTEM_PROMPT,
        tools=_tools(),
        output_config={"effort": "low"},  # fast replies for conversation
        cache_control={"type": "ephemeral"},  # reuse the long tool list between turns
        # If a request is declined, the API retries it on a suitable fallback model.
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",
        messages=_history,
    ) as stream:
        for text in stream.text_stream:
            if on_text:
                on_text(text)
        return stream.get_final_message()


def _run_tools(calls, on_tool):
    """Run Claude's tool calls; independent ones run at the same time."""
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


def ask(prompt, on_tool=None, on_text=None):
    """Send `prompt` to Claude, run any skills it calls, and return the full reply.

    on_text(chunk) receives reply text as it streams in, so it can be spoken right away.
    on_tool(name, args) is called before each skill runs (e.g. to show progress).
    """
    if len(_history) >= MAX_HISTORY_MESSAGES:
        reset()

    _history.append({"role": "user", "content": prompt})
    answered = False  # once Claude has replied, history is only ever appended to
    bad_json = 0

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            response = _stream(on_text)
        except ValueError:  # a tool input arrived as JSON the SDK couldn't parse: ask again
            bad_json += 1
            if bad_json > 2:
                return _fail(answered, "Sorry, something went wrong with my answer. Please try again.")
            continue
        except anthropic.AuthenticationError:
            return _fail(answered, NOT_SIGNED_IN)
        except TypeError as e:  # the SDK found no key or sign-in at all
            if "authentication" not in str(e).lower():
                raise
            return _fail(answered, NOT_SIGNED_IN)
        except anthropic.RateLimitError:
            return _fail(answered, "I'm getting too many requests right now. Please try again in a minute.")
        except anthropic.APIStatusError as e:
            return _fail(answered, f"My brain returned an error, status {e.status_code}. Please try again.")
        except anthropic.APIConnectionError:
            return _fail(answered, "I can't connect to the internet right now. Please check your connection.")

        if response.stop_reason == "refusal":
            return _fail(answered, "Sorry, I can't help with that one.")

        # Keep the full response content (including thinking blocks) unchanged in history.
        _history.append({"role": "assistant", "content": response.content})
        answered = True
        reply = " ".join(b.text for b in response.content if b.type == "text").strip()

        if response.stop_reason == "pause_turn":  # a long web search: let it continue
            continue

        tool_calls = [b for b in response.content if b.type == "tool_use"]
        if not tool_calls:
            return reply or "I'm not sure what to say to that."

        # Every tool call must get a result, all in one message.
        if response.stop_reason == "tool_use":
            outputs = _run_tools(tool_calls, on_tool)
        else:  # reply was cut off mid-call: don't run a half-written input
            outputs = ["This tool call was cut off and did not run."] * len(tool_calls)
        _history.append({"role": "user", "content": [
            {"type": "tool_result", "tool_use_id": c.id, "content": out}
            for c, out in zip(tool_calls, outputs)]})
        if response.stop_reason != "tool_use":
            return reply or "Sorry, my answer got cut off. Please ask again."

    return "That took more steps than I expected, so I stopped. Please try asking another way."


def _fail(answered, message):
    # Nothing was answered yet: drop the unanswered prompt so history stays valid.
    if not answered:
        _history.pop()
    return message
