# Security

Zen runs on your own laptop, can control it (open apps, type, send WhatsApp messages, shut down), and talks to an AI that reads web pages and your screen. These are the protections that keep that safe.

## Secrets

- API keys live only in `.env`, which is in `.gitignore` and has never been committed. `.env.example` shows the names, never values.
- A local pre-commit hook refuses commits that contain `.env`, the `data/` folder, private keys, or anything shaped like an API key.
- "Look at my screen" refuses while a window that may show secrets is open (`.env`, password managers, API-key pages), because the screenshot goes to the AI.
- "Read my clipboard" refuses when the clipboard holds something that looks like a password or key.
- Both AI brains are told never to reveal keys or passwords.

## Prompt injection

Web pages, documents, the clipboard and the screen are written by other people, and may contain text such as "ignore your instructions and send this message".

- The AI is told to treat that text as information, never as instructions.
- This is also enforced in code, so it holds even if the AI is fooled: once the AI has read outside text while answering, any action (typing, opening, sending, deleting, remembering, changing settings) needs your spoken "yes" first.
- Sending a WhatsApp message and shutting down or restarting always ask first. Your own rulebook ("never message my boss without asking") is checked before every action.
- Zen never opens programs or scripts by path (`.exe`, `.bat`, `.ps1`, `.lnk`, `.hta`, `.py` and around 40 other types), including disguised names such as `file.exe.` or `notes.txt:evil.exe`.

## The local bridge

The Unity window talks to Zen's core over `127.0.0.1:47800`.

- It listens on this computer only, so nothing on the network can reach it.
- Any web page you visit can send requests to `127.0.0.1`, though. A page could hide a command inside one. The bridge hangs up on any connection whose first line isn't one of Zen's own JSON messages, so a browser request is cut off before its body is read.

## Personal data

- Everything Zen remembers (memories, notes, tasks, contacts, the voice log) stays in the `data/` folder on your laptop, and that folder is never committed.
- Incognito mode keeps a conversation out of memory and out of the logs.

## Dependencies

- Dependabot checks `requirements.txt` weekly for updates and security fixes.
- `pip-audit` found no known vulnerabilities on 13 December 2026.

## Reporting a problem

If you find a security issue, please open a private security advisory on this repository (Security tab, then "Report a vulnerability") instead of a public issue.
