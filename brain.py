"""Jarvis's brain: Claude answers questions and uses Jarvis's skills as tools.

Every skill in skills.py is offered to Claude as a tool, so a request like
"remind me to call Ammi when it's 5 o'clock" or "is it colder in Lahore than
Karachi?" makes Claude call the right skills, then answer in one or two
spoken sentences. Claude can also search the web for up-to-date facts.

Credentials are read automatically by the SDK: run `ant auth login` once,
or set ANTHROPIC_API_KEY in your .env file.
"""

import os

import anthropic

import skills

MODEL = os.getenv("JARVIS_MODEL", "claude-opus-5-5")
WEB_SEARCH = os.getenv("JARVIS_WEB_SEARCH", "on").lower() not in ("off", "0", "false", "no")
MAX_TOOL_ROUNDS = 8  # stop a runaway chain of tool calls

# Replies are spoken aloud, so keep them short and free of markdown.
SYSTEM_PROMPT = (
    "You are Jarvis, a friendly voice assistant running on Warda's Windows laptop. "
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


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def _tools():
    tools = skills.tool_definitions()
    if WEB_SEARCH:
        tools.append({"type": "web_search_20260209", "name": "web_search", "max_uses": 3})
    return tools


def reset():
    """Forget the current conversation."""
    _history.clear()


def _create():
    return _get_client().beta.messages.create(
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
    )


def ask(prompt, on_tool=None):
    """Send `prompt` to Claude, run any skills it calls, and return the spoken reply.

    on_tool(name, args) is called before each skill runs (e.g. to show progress).
    """
    if len(_history) >= MAX_HISTORY_MESSAGES:
        reset()

    _history.append({"role": "user", "content": prompt})
    answered = False  # once Claude has replied, history is only ever appended to

    for _ in range(MAX_TOOL_ROUNDS):
        try:
            response = _create()
        except anthropic.AuthenticationError:
            return _fail(answered, "I can't reach my brain because I'm not signed in. "
                         "Please run ant auth login, or add your Anthropic API key to the dot env file.")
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
        results = []
        for call in tool_calls:
            if response.stop_reason == "tool_use":
                if on_tool:
                    on_tool(call.name, call.input)
                output = skills.run(call.name, call.input)
            else:  # reply was cut off mid-call
                output = "This tool call was cut off and did not run."
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": output})
        _history.append({"role": "user", "content": results})
        if response.stop_reason != "tool_use":
            return reply or "Sorry, my answer got cut off. Please ask again."

    return "That took more steps than I expected, so I stopped. Please try asking another way."


def _fail(answered, message):
    # Nothing was answered yet: drop the unanswered prompt so history stays valid.
    if not answered:
        _history.pop()
    return message
