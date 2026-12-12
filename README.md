# Z.E.N. (Zero-Effort Navigator)

**Zen** is a hands-free AI assistant for Windows, with **Claude** as its brain. It has **71 skills**, an animated desktop HUD, a natural voice and a **"Hey Zen"** wake word. It runs your PC, **sees your screen and webcam**, fetches live information, and keeps your tasks, notes, routines and memories. For anything else, Claude answers, and it can use every one of those skills itself.

> "Hey Zen, what's this error on my screen?" · "Good morning" · "Study mode" · "Remind me to drink water in 20 minutes" · "Is it a good day for a walk?" (Claude checks the weather, then answers)

Created by **Warda Rehman**.

## What makes it different
- **It sees.** Claude can look at your screen ("explain this error", "summarise this page") or through the webcam ("what am I holding?").
- **It acts.** Claude can call any of the 71 skills (and search the web) to get things done, not just talk about them.
- **It's fast.** Common commands are matched instantly and for free. Claude's answers are spoken sentence by sentence as they stream in, and phrases Zen has said before play instantly from a cache.
- **It's hands-free.** Say "Hey Zen", then ask follow-ups without the wake word. With the offline wake-word model, saying "Hey Zen" also interrupts it.
- **It remembers.** Long-term memories, reminders and alarms that survive restarts, focus-time tracking, and routines you create just by asking.
- **It's careful.** Shutting down, emptying the recycle bin, sending WhatsApp messages and clearing tasks always ask "are you sure?" first.

## How it works
```
 "Hey Zen" ─► listener.py ─► zen.py ─► router.py ──match──► skills.py ─► voice.py speaks
                                │                                 ▲
                                └──no match──► brain.py (Claude) ─┘ uses skills as tools
 hud.py shows it all: the glowing core (asleep / listening / thinking / speaking), the conversation,
 clock, weather, system stats, tasks, reminders and focus time.
```

## What it can do
| Area | Try saying |
|---|---|
| Apps, sites, folders | "open notepad / vs code / spotify", "open my portfolio", "open downloads", "close chrome", "find the file named resume" |
| Search | "search for python courses", "play shape of you on youtube", "search wikipedia for alan turing" |
| Live info | "weather in karachi", "forecast for lahore", "news about technology", "where am I", "what's my ip address" |
| Time | "set a timer for 5 minutes", "remind me to call Ammi in 1 hour", "set an alarm for 7:30 am", "what are my reminders" |
| Productivity | "add buy milk to my to do list", "show my tasks", "complete task 1", "take a note that the exam is on monday", "read my notes" |
| Memory | "remember that my favourite colour is purple", "what do you remember", "forget purple" |
| Words & maths | "meaning of serendipity", "translate good morning into urdu", "calculate 15 percent of 2400", "solve x squared minus 4 equals 0", "convert 100 dollars to rupees" |
| Computer | "system info", "battery", "volume up", "mute", "set brightness to 60", "pause the music", "next song", "switch the window", "show desktop", "lock my laptop", "shut down the computer" |
| Screen & camera | "take a screenshot", "open the camera", "take a selfie", "read my clipboard", "type hello world" |
| Social | "save contact Ammi as +92...", "send a whatsapp message to Ammi saying I'm on my way", "instagram profile of nasa" |
| Fun | "tell me a joke", "flip a coin", "roll a dice" |
| Vision | "what's on my screen?", "explain this error", "summarise this page", "look at me", "what am I holding?" |
| Your day | "good morning" (weather, reminders, tasks, headlines), "what's my day like" |
| Routines | "zen mode", "study mode", "coding mode", "night mode", "create a routine called gaming that opens Steam and Discord" |
| Focus | "start a focus session", "focus for 45 minutes", "how long did I study today?" |
| Settings | "turn on dark mode", "light mode" |
| Anything else | Claude answers, and remembers the conversation. Say "new conversation" to start fresh. |

Weather, news, Wikipedia, dictionary, translation and currency all work **without API keys**.

## Setup
Requirements: Windows and Python 3.12 (some voice packages don't install on 3.14 yet).

```bash
py -3.12 -m venv .venv
.venv\Scripts\activate
set PYTHONUTF8=1
pip install -r requirements.txt
```

Connect Claude (pick one):
```bash
ant auth login          # or put ANTHROPIC_API_KEY in .env
```
Optional: copy `.env.example` to `.env` to add your own news or weather keys, a default WhatsApp number, or to switch off web search.

## Run
Double-click **Start Zen.bat**, or:
```bash
python zen.py              # the HUD window, with voice
python zen.py --console    # in the terminal, no window
python zen.py --text       # type instead of talking
python zen.py --mute       # don't speak replies
python zen.py --no-wake    # answer every phrase, no "Hey Zen" needed
```
Say "bye" to stop, "stop" to cut Zen off. To see every skill: `python skills.py`.

Optional settings for `.env`: `ZEN_VOICE_NAME` (any edge-tts voice, default `en-GB-RyanNeural`), `ZEN_VOICE_RATE` (-10 to 10), `ZEN_NEURAL_VOICE=off` (use the Windows voice), `ZEN_WAKE_THRESHOLD` (0 to 1, default 0.5; lower is more sensitive), `ZEN_LANGUAGE` (speech recognition language, default `en-IN`).

## The "Hey Zen" wake word
Zen hears its name in one of two ways:
- **Name spotting (works out of the box).** Zen turns what it hears into text with speech recognition and wakes when you say "Zen". Simple, but it sends nearby speech to Google's speech service to check for the name.
- **Offline model (recommended).** Train a custom [openWakeWord](https://github.com/dscripka/openWakeWord) model for "hey zen" with its free automatic training notebook (it uses synthetic voices, so no recordings are needed), and save it as `models/hey_zen.onnx`. Zen picks it up automatically: the wake word then runs privately on your laptop, reacts instantly, and can interrupt Zen mid-sentence.

## Tests
```bash
python -m unittest discover tests -v
```
29 offline tests cover the command router (70+ example phrases), wake-name spotting, maths, tasks, notes, memory, routines, focus sessions, reminders that survive restarts, the safety confirmations, and Claude's tool loop (using a fake Claude, so no API cost).

## Project structure
| File | Purpose |
|---|---|
| `zen.py` | The assistant loop: wake word, commands, follow-ups, interruptions, confirmations |
| `hud.py` | The animated desktop window |
| `voice.py` | Neural voice with streaming, parallel synthesis and a phrase cache |
| `listener.py` | Always-open microphone, wake word, speech to text |
| `router.py` | Matches spoken commands to skills instantly |
| `skills.py` | All 71 skills, also offered to Claude as tools |
| `brain.py` | Claude: streaming answers, tool use, vision, web search, error handling |
| `tests/` | Offline tests |
| `data/` | Your tasks, notes, memories, routines, reminders, focus log, contacts, screenshots and voice cache (git-ignored, stays on your PC) |
