# Jarvis: Python Voice Assistant with Claude as its Brain

A voice assistant for Windows with **60 skills**. It runs your PC, fetches live information, and keeps your tasks, notes and memories. **Claude** handles everything else, and it can use every one of those skills itself.

> "Remind me to drink water in 20 minutes" · "What's the weather in Lahore?" · "Convert 100 dollars to rupees" · "Is it a good day for a walk?" (Claude checks the weather, then answers)

## How it works
```
 you speak ─► jarvis.py ─► router.py ──match──► skills.py ─► Jarvis speaks the result
                              │                    ▲
                              └─no match─► brain.py (Claude) ─uses skills as tools─┘
```
- **router.py** recognises common commands instantly. It's free and works offline.
- **brain.py** sends everything else to Claude. Claude can call any skill (and search the web), then answers in a sentence or two.
- **skills.py** holds every skill. Each one is a plain function that returns what Jarvis should say.
- Risky actions (shutdown, emptying the recycle bin, sending WhatsApp messages, clearing tasks) always ask **"are you sure?"** first.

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
| Anything else | Claude answers, and remembers the conversation. Say "new conversation" to start fresh. |

Weather, news, Wikipedia, dictionary, translation and currency all work **without API keys**.

## Setup
Requirements: Windows and Python 3.12 (some voice packages don't install on 3.14 yet).

```bash
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Connect Claude (pick one):
```bash
ant auth login          # or put ANTHROPIC_API_KEY in .env
```
Optional: copy `.env.example` to `.env` to add your own news or weather keys, a default WhatsApp number, or to switch off web search.

## Run
```bash
python jarvis.py           # talk to Jarvis
python jarvis.py --text    # type instead (no microphone needed)
python jarvis.py --mute    # print replies without speaking
```
Say "bye" or "exit" to stop. To see every skill: `python skills.py`.

## Tests
```bash
python -m unittest discover tests -v
```
The tests cover the command router (60 example phrases), maths, tasks, notes, memory, the safety confirmations, and Claude's tool loop (using a fake Claude, so no API cost).

## Project structure
| File | Purpose |
|---|---|
| `jarvis.py` | Voice in and out, typing mode, confirmations, main loop |
| `router.py` | Matches spoken commands to skills |
| `skills.py` | All 60 skills, also offered to Claude as tools |
| `brain.py` | Claude: conversation, tool use, web search, error handling |
| `tests/` | Offline tests |
| `data/` | Your tasks, notes, memories, contacts, screenshots and photos (git-ignored, stays on your PC) |
