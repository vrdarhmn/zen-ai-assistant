"""Jarvis's brain: conversational answers from Claude (Anthropic API).

Credentials are read automatically by the SDK: run `ant auth login` once,
or set ANTHROPIC_API_KEY in your .env file.
"""

import os

import anthropic

MODEL = os.getenv("JARVIS_MODEL", "claude-opus-5-5")

# Replies are spoken aloud, so keep them short and free of markdown.
SYSTEM_PROMPT = (
    "You are Jarvis, a friendly voice assistant running on Warda's Windows laptop. "
    "Your replies are read aloud by a text-to-speech engine, so answer in plain, "
    "natural spoken sentences: no markdown, bullet points, code blocks, emojis or URLs. "
    "Keep answers to one to three short sentences unless Warda asks for more detail. "
    "If you are not sure about something, say so briefly instead of guessing."
)

# A long chat is started fresh rather than trimmed, so the history sent to the
# API is never edited (Claude Opus 5.5 checks that replayed history is unchanged).
MAX_HISTORY_MESSAGES = 40

_client = None
_history = []


def _get_client():
    global _client
    if _client is None:
        _client = anthropic.Anthropic()
    return _client


def reset():
    """Forget the current conversation."""
    _history.clear()


def ask(prompt):
    """Send `prompt` to Claude and return the spoken reply as a string."""
    if len(_history) >= MAX_HISTORY_MESSAGES:
        reset()

    _history.append({"role": "user", "content": prompt})
    try:
        response = _get_client().beta.messages.create(
            model=MODEL,
            max_tokens=1024,  # short spoken answers
            system=SYSTEM_PROMPT,
            output_config={"effort": "low"},  # fast replies for conversation
            # If a request is declined, the API retries it on a suitable fallback model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=_history,
        )
    except anthropic.AuthenticationError:
        _history.pop()
        return ("I can't reach my brain because I'm not signed in. "
                "Please run ant auth login, or add your Anthropic API key to the dot env file.")
    except anthropic.RateLimitError:
        _history.pop()
        return "I'm getting too many requests right now. Please try again in a minute."
    except anthropic.APIStatusError as e:
        _history.pop()
        return f"My brain returned an error, status {e.status_code}. Please try again."
    except anthropic.APIConnectionError:
        _history.pop()
        return "I can't connect to the internet right now. Please check your connection."

    if response.stop_reason == "refusal":
        _history.pop()
        return "Sorry, I can't help with that one."

    # Keep the full response content (including thinking blocks) unchanged in history.
    _history.append({"role": "assistant", "content": response.content})

    reply = " ".join(b.text for b in response.content if b.type == "text").strip()
    return reply or "I'm not sure what to say to that."
