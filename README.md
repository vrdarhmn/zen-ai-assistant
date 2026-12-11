# Jarvis — Python Voice Assistant

A voice assistant for Windows that listens to your commands, controls your PC, and answers anything else with **Claude** as its brain.

## What it can do
- **Ask it anything:** any command Jarvis doesn't recognise goes to Claude, which answers out loud and remembers the conversation. Say "new conversation" to start fresh.
- **Apps and system:** open or close Notepad, Calculator, Chrome and Command Prompt; switch windows; volume; system info; battery; shutdown, restart and sleep.
- **Web:** Google, YouTube (search and play), Wikipedia, Facebook, Stack Overflow, Instagram profiles.
- **Information:** weather, news headlines, IP address and location, word meanings, maths solving, translation.
- **Productivity:** to-do list, voice notes, clipboard reader, screenshots, camera, music, WhatsApp test message.

## Setup
Requirements: Windows, Python 3.10+, and a microphone.

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

Connect Claude, either way:
```bash
ant auth login          # or put ANTHROPIC_API_KEY in .env
```

Optional keys: copy `.env.example` to `.env` and fill in the services you want (news, weather, WhatsApp). Jarvis tells you out loud if a key it needs is missing.

## Run
```bash
python jarvis.py
```
Say "exit", "goodbye" or "bye" to stop.

## Project structure
| File | Purpose |
|---|---|
| `jarvis.py` | Voice loop, speech in/out, and all commands |
| `brain.py` | Claude conversation (model, prompt, memory, error handling) |
| `.env.example` | Template for your private keys |
