# Z.E.N. (Zero-Effort Navigator)

**Zen** is a hands-free AI assistant for Windows, with **Google Gemini** (free tier) as its brain. It has **104 skills**, an animated desktop HUD, a natural voice and a **"Hey Zen"** wake word. It runs your PC, **sees your screen and webcam**, fetches live information, and keeps your tasks, notes, routines and memories. For anything else, Gemini answers, and it can use every one of those skills itself.

> "Hey Zen, what's this error on my screen?" · "Good morning" · "Study mode" · "Remind me to drink water in 20 minutes" · "Is it a good day for a walk?" (Gemini checks the weather, then answers)

Created by **Warda Rehman**.

![Zen answering a computer science question during a focus session](docs/screenshots/zen-technical-answer.png)

| Speaks and writes Urdu | Explains every answer |
|---|---|
| ![Zen answering questions asked in Urdu, in Urdu script](docs/screenshots/zen-urdu.png) | ![The "why I said that" card: what Zen was asked, the route it took, the tools, memories and rules involved](docs/screenshots/zen-why-card.png) |

Zen understands English in any accent, Urdu and Roman Urdu. Ask in Urdu script and it answers in proper Urdu, written right to left and read aloud by a Pakistani voice; otherwise it answers in English. Ask it a computer science question (processes and threads, quicksort, deadlock, TCP, normalisation) and it explains the idea, how it works and an example.

Zen controls your computer, so it is built to be safe: see [SECURITY.md](SECURITY.md) for how it keeps keys private, resists instructions hidden in web pages and documents, and locks down its local connection.

## What makes it different
- **It sees.** Gemini can look at your screen ("explain this error", "summarise this page") or through the webcam ("what am I holding?").
- **It acts.** Gemini can call any of the 104 skills (and search the web quietly, without opening anything) to get things done, not just talk about them.
- **It's fast.** Common commands are matched instantly and for free. Gemini's answers are spoken sentence by sentence as they stream in, and phrases Zen has said before play instantly from a cache.
- **It's hands-free.** Say "Hey Zen", then ask follow-ups without the wake word. The wake word runs offline, and saying "Zen" also interrupts it.
- **It remembers.** Long-term memories, reminders and alarms that survive restarts, focus-time tracking, and routines you create just by asking.
- **It's careful.** Shutting down, emptying the recycle bin, sending WhatsApp messages and clearing tasks always ask "are you sure?" first.

## How it works
```
 "Hey Zen" ─► listener.py ─► zen.py ─► router.py ──match──► skills.py ─► voice.py speaks
                                │                                 ▲
                                └──no match──► brain.py (Gemini) ─┘ uses skills as tools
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
| Anything else | Gemini answers, and remembers the conversation. Say "new conversation" to start fresh. |

Weather, news, Wikipedia, dictionary, translation and currency all work **without API keys**.

## Setup
Requirements: Windows and Python 3.12 (some voice packages don't install on 3.14 yet).

```bash
py -3.12 -m venv .venv
.venv\Scripts\activate
set PYTHONUTF8=1
pip install -r requirements.txt
```

Connect the brain (free): get a Gemini key at https://aistudio.google.com/apikey (a Google account is enough, no card), copy `.env.example` to `.env` and put the key on the `GEMINI_API_KEY=` line. Without a key, all the built-in commands still work; only open questions need it. The free tier allows about 5 requests a minute per model, so when Zen's main model (Gemini 3.5 Flash) runs out it carries on with Gemini 3.5 Flash-Lite until the main one is free again.

Optional: in `.env` you can also add your own news or weather keys, a default WhatsApp number, or to switch off web search.

## Run
Double-click **Start Zen.bat**, or:
```bash
python zen.py              # the Unity frontend if it's built, otherwise the simple HUD window
python zen.py --classic    # always use the simple HUD window
python zen.py --core       # only Zen's core, for the Unity frontend running in the Unity Editor
python zen.py --console    # in the terminal, no window
python zen.py --text       # type instead of talking
python zen.py --mute       # don't speak replies
python zen.py --no-wake    # answer every phrase, no "Hey Zen" needed
```
Say "bye" to stop, "stop" to cut Zen off. To see every skill: `python skills.py`.

Optional settings for `.env`: `ZEN_VOICE_NAME` (force one edge-tts voice; by default English is spoken by the British `en-GB-RyanNeural` and Urdu by the Pakistani `ur-PK-AsadNeural`; Zen understands any accent, Urdu and Roman Urdu but answers in English unless asked otherwise; say "change your voice to pakistani / female / american / old" to switch), `ZEN_VOICE_RATE` (-10 to 10), `ZEN_LANGUAGES` (speech recognition languages tried in order, default `en-IN,ur-PK`, so any accent and Urdu work), `ZEN_NEURAL_VOICE=off` (use the Windows voice), `ZEN_WAKE_THRESHOLD` (custom wake-word models only: 0 to 1, default 0.5; lower is more sensitive), `ZEN_SPOTTER_MODEL` (folder of a different Vosk model), `ZEN_LANGUAGE` (speech recognition language, default `en-IN`).

Zen follows the speaker and microphone Windows is using, so plugging in a headset mid-conversation just works (needs `pycaw`). It accepts yes or no in English or Urdu ("haan", "theek hai, bhej do", "nahi"), matches contact names the way they sound ("Vardha" finds Warda), and if it hears you but can't make out the words it asks you to say it again instead of going quiet.

## Your own knowledge base (RAG)
`knowledge.py` lets Zen answer from your own files: lecture notes, assignments, PDFs, Word files, code. Say **"learn the file lecture 3.pdf"** (or drop files in the folder that **"open my knowledge folder"** opens), then ask **"when is my OS quiz?"** or **"search my notes for deadlocks"**. Zen splits each file into short passages and stores an embedding (a list of numbers capturing the meaning) for each one, so it finds the right passage even when you use different words, and says which file the answer came from. Your notes and memories are searched the same way. Embeddings come from Ollama on your laptop when it's installed (private and offline), otherwise from Gemini's free embedding model, otherwise plain keyword matching.

## The offline brain (Ollama)
`local_brain.py` runs a small open model (Qwen, Llama or Gemma) on your laptop with [Ollama](https://ollama.com): free, private, no internet needed. Zen uses it automatically when Gemini can't answer (no internet, or the free per-minute limit is used up). Say **"set up the offline brain"** once to download it (qwen3.5:2b, the newest small Qwen, about 2.7 GB, plus embeddinggemma for searching your files offline), **"use the offline brain"** to keep everything on the laptop, **"use Gemini"** for online only, or **"use automatic mode"** for both. Small models are slow when they have to read every skill, so for each question Zen offers only the ten skills that best match it. Tested on an 8 GB laptop: about 25 seconds for the first answer while the model loads, then 1 to 8 seconds, including tool use (time, tasks, searching your documents).

## Places, routes and traffic
All free, in `places.py`:
- **"Where am I?"** Your street and area from Windows location (usually within about 100 metres), or your city from the internet connection if Windows location is off.
- **"Food near me"**, "pizza places near me", "hotels nearby", "nearest pharmacy", "universities nearby", or **"what's near me"** for the nearest of each kind (food, cafe, shops, groceries, hotel, university, hospital, pharmacy, ATM, petrol, mosque, park). Data from OpenStreetMap, with a backup source when its places servers are busy.
- **"Directions to Frere Hall"**, "how do I get to Karachi University by bike", "shortest route to number 2 on foot": the shortest route, how long it takes, the fastest alternative and the first turns.
- **"Traffic to Saddar"**: live travel time and traffic delay with a free [TomTom](https://developer.tomtom.com) key (`TOMTOM_API_KEY` in `.env`). **"Show it on the map"** opens Google Maps with the route and live traffic.
- **In the window:** a radar card with you in the middle and each place as a glowing dot at its real direction and distance (north is up), a numbered list beside it, and a route card with the distance, the travel time and the traffic delay. Click it to close it.
- Follow-ups work: "directions to number 1", then "how long to walk there?", then "show it on the map".

Your position is only sent to these map services when you ask a location question; Zen doesn't track you in the background.

## Life and trust tools
All offline and free (`life.py`):
- **Prediction ledger.** "I predict I'll finish the report by Friday" or "I'm 80% sure that Ali will win". On the day, Zen asks whether it came true (just say yes or no) and keeps a calibration score that shows if you tend to be over- or under-confident.
- **Rulebook.** Rules in plain words: "never message my boss without asking", "never shut down the computer", "don't spend over 1000 rupees". Zen checks every action against them, whether you asked for it directly or Gemini chose it, and refuses or asks first.
- **Forget ritual.** "Forget that" or "forget biryani" really deletes the memory, including notes and any cached spoken copies. In the frontend, its star swells and bursts into dust.
- **Incognito.** "Go incognito": nothing is saved (no memories, notes, predictions, capsules, voice cache or history), and the conversation is dropped when you leave.
- **Time capsules.** "Time capsule: you did it, when I get my first salary", or "...on 1 January". They open the moment you mention the event, or on the date.
- **People memory.** "Remember that Ali's sister was in hospital". The next time you mention Ali, Zen gently reminds you to ask.
- **Anniversaries.** "Three months ago today you told me...", 100 days together, garden milestones.
- **Interrupt budget.** "Interrupt me at most 3 times a day". Zen holds the rest until you ask "what did I miss?". "Quiet mode" holds everything that isn't urgent; reminders you set always come through.
- **"Why did you say that?"** Explains which route, tools, memories and rules shaped the last answer (the WHY? button draws it as a graph).
- **Work mode.** "Start work mode": focus music, quiet mode and a 25-minute focus session.
## The Unity frontend
`unity/` is a Unity 6 project that gives Zen a futuristic 3D interface:
- **A living avatar instead of a face:** a glowing entity made of about 14,000 particles, all moved on the graphics card. Calm swirls flow around it when it's idle. While it reasons, it pulls into a tight, fast three-armed spiral. When it finds an answer, it bursts into a bloom of light.
  - **Lip-sync without a face:** the spectrum of Zen's voice (8 frequency bands) reaches every particle, so the body pulses with each sound it says.
  - **Emotions:** the colour blends with the mood of each reply. When Zen isn't sure, particles blink out and jitter, so it literally flickers.
  - **Eye contact:** a bright nucleus looks at you. By default it follows your mouse pointer, and when the mouse rests it looks straight at you. Say "eye contact on" (or click **EYES**) and Zen uses your webcam with Google's MediaPipe face detector to follow your head around the room. Only the position of your face is used: frames are never saved or sent anywhere. "Eye contact off" closes the camera.
- **A holographic frame around it** that reacts to Zen's real voice and to your microphone: tilted rings, orbiting lights, a clock face and a ring of 120 waveform bars. It turns teal when listening and amber when thinking.
- **Bloom post-processing:** bright parts spill soft light, with a faint colour fringe towards the edges and a split-second glitch whenever Zen changes state.
- **A boot sequence**, then panels that fade in one by one, with scanning lines sweeping across them.
- **Live system telemetry:** CPU, memory, battery and disk meters, a one-minute CPU graph, network speed, and a process monitor showing the five busiest programs.
- **Your day:** clock, date and weather; a to-do list where you click a task to tick it off; reminders; and a focus-session countdown, plus a ring around the core that empties as the session runs down.
- **The conversation:** Zen's replies type themselves out. The command bar suggests matching skills as you type (Tab completes). Use **MIC** or **Ctrl+Space** to talk without saying "Hey Zen", and **Stop** to interrupt.
- **Pop-up notifications** when a reminder or timer goes off.
- **Emotions you can see:** Zen reads the mood of its own replies. The core warms up and grows livelier when the news is good, cools to violet when it's bad, and flickers when Zen isn't sure of its answer. The readout shows the mood and how confident Zen is.
- **Watch it think:** words from your request float up as embers while Zen works, and each tool shows up as an object: a probe streaks off for a web search, a glowing card flies in when it reads a memory or document.
- **A 3D memory palace** (Memory Palace button, the **M** key, or "show my memory palace"): every memory and note is a star. Related ones form constellations, older ones drift further out and dim, important ones glow brighter. Drag to orbit, scroll to zoom, hover to read. When Zen uses a memory to answer you, the camera flies to that star and a beam of light links it to the core. "Show me everything about my startup" flies you through those memories in date order.
- **A world that follows yours:** the scene changes with the real time of day (stars at night) and the weather outside (rain, snow, fog, lightning).
- **A focus garden:** a glowing tree that grows each time you finish a task, and droops and turns amber while old tasks sit waiting.
Everything is generated in code (a few small shaders, no image files). Unity talks to Python through `bridge.py` over a local connection (`127.0.0.1:47800`) that nothing outside your laptop can reach.

**Build it once:** open `unity/` in Unity Hub (Unity 6000.3), then choose the menu **Zen → Build Windows App**. This creates `unity/Build/Zen.exe`. From then on, `Start Zen.bat` / `python zen.py` opens the Unity frontend. Opening `Zen.exe` directly also starts Zen's Python core. Closing the window closes Zen. F11 toggles full screen.

To work on the frontend inside the Unity Editor, run `python zen.py --core` and press Play.
## The "Hey Zen" wake word
Zen listens for its name **offline, on your laptop**. A small [Vosk](https://alphacephei.com/vosk/) speech model (about 40 MB, downloaded automatically the first time Zen starts) listens only for "Zen". It also knows a list of soundalike words such as "seven", "then", "Jen" and "zinc", so those don't wake it by mistake. Nothing you say leaves the computer until you say the name. Only that one sentence is then sent to speech recognition, so "Hey Zen, what's the time?" works in one breath. Saying "Zen" while it's talking interrupts it.

In tests with four different neural voices, it woke for every "Hey Zen" and ignored 78 of 80 sentences with similar sounds (the two misses were "zenith"). Checking the microphone uses a fraction of one CPU core, and it reacts about half a second after you stop speaking.

Other options:
- **Custom model.** Train an [openWakeWord](https://github.com/dscripka/openWakeWord) model for "hey zen" with its free automatic training notebook (synthetic voices, no recordings needed) and save it as `models/hey_zen.onnx`. Zen uses it instead of the spotter.
- **Online fallback.** If the offline model can't be downloaded, Zen sends each phrase to Google's speech service and wakes when it contains "Zen".

## Tests
```bash
python -m unittest discover tests -v
```
92 offline tests cover the command router (70+ example phrases, plus two commands in one sentence), places and routes (with fake map services), reminders at a clock time ("tomorrow at 9am"), wake-name spotting, maths, tasks, notes, memory, routines, focus sessions, reminders that survive restarts, the safety confirmations, the link to the Unity frontend, the memory map and mood reading, the life and trust tools, eye contact (with a fake camera; the real webcam is never opened), and Gemini's tool loop (using a fake Gemini, so no internet or quota is used).

## Project structure
| File | Purpose |
|---|---|
| `zen.py` | The assistant loop: wake word, commands, follow-ups, interruptions, confirmations |
| `hud.py` | The simple built-in HUD window (tkinter) |
| `bridge.py` | The local link that streams Zen's state to the Unity frontend and takes commands back |
| `unity/` | The futuristic Unity 6 frontend (holographic core, telemetry panels, conversation) |
| `voice.py` | Neural voice with streaming, parallel synthesis and a phrase cache |
| `listener.py` | Always-open microphone, wake word, speech to text |
| `router.py` | Matches spoken commands to skills instantly |
| `skills.py` | All 104 skills, also offered to Gemini as tools |
| `life.py` | Life and trust tools: predictions, rulebook, forgetting, incognito, time capsules, people, anniversaries, interrupt budget |
| `eyes.py` | Eye contact: the webcam and MediaPipe find your head so the avatar looks at you (only when you turn it on) |
| `places.py` | Exact location, nearby places, shortest routes, live traffic, maps |
| `knowledge.py` | Knowledge base (RAG): reads your documents and searches them, your notes and memories by meaning |
| `local_brain.py` | The offline brain: a small open model through Ollama, with a few fitting skills per question |
| `mind.py` | Free, offline "thinking" for the frontend: the mood of a reply, the 3D memory map, related memories |
| `brain.py` | Gemini: streaming answers, tool use, vision, backup models when the free per-minute limit is reached, friendly errors (no extra package needed) |
| `tests/` | Offline tests |
| `data/` | Your tasks, notes, memories, routines, reminders, focus log, contacts, screenshots and voice cache (git-ignored, stays on your PC) |
