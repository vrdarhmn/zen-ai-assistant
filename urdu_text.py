"""Urdu (and Arabic) text made ready for Zen's window.

Unity's text component draws each letter on its own, left to right, so "اس میں" shows up as separate,
reversed letters. Here the letters are joined into their connected shapes, each line is put in
right-to-left order, and long text is wrapped first, so the lines read top to bottom in the right
order. English mixed into a sentence stays readable.
"""
import re
import textwrap

ARABIC = re.compile(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]")
LINE = 58   # characters per line: shorter than the conversation panel, so Unity never re-wraps a line

_reshaper = None


def has_urdu(text):
    return bool(ARABIC.search(str(text or "")))


def _direction(line):
    """Right to left if the line starts with Urdu, left to right if it starts with English
    ("In Urdu: صبح بخیر" reads from the left)."""
    first = re.search(r"[A-Za-z؀-ۿݐ-ݿ]", line)
    return "L" if first and first.group().isascii() else "R"


def for_screen(text, width=LINE):
    """Text as it should be drawn: unchanged unless it contains Urdu or Arabic letters."""
    text = str(text or "")
    if not has_urdu(text):
        return text
    global _reshaper
    try:
        import arabic_reshaper
        from bidi import get_display
    except ImportError:   # libraries missing: show it as before rather than not at all
        return text
    if _reshaper is None:
        _reshaper = arabic_reshaper.ArabicReshaper(configuration={"delete_harakat": False})
    lines = []
    for paragraph in text.splitlines() or [""]:
        for line in textwrap.wrap(paragraph, width) or [""]:
            lines.append(get_display(_reshaper.reshape(line), base_dir=_direction(line)))
    return "\n".join(lines)
