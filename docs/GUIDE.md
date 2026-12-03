# Getting started with Aeon

Aeon is a voice assistant that lives on your computer. You talk, it answers out
loud, and it can do real work for you: open apps, search the web, write files,
read your screen and click through it.

## 1. Add your keys (one time)
Open the **API keys** tab and paste:
- **Google Gemini API key** (required). This is Aeon's voice. It's free:
  go to aistudio.google.com/apikey, sign in, press *Create API key*, copy it.
- **Anthropic (Claude) API key** (optional). This is Aeon's working brain, which does the jobs.
  If you already use Claude Code and are logged in, leave it empty.
  Otherwise create a key at console.anthropic.com.
- ElevenLabs / Gladia (optional): a nicer voice and a backup ear.

Press **Save**. Keys stay on your computer only, in a private file.

## 2. Start Aeon
- **Windows:** the *Aeon* shortcut on your desktop or Start menu.
- **Linux:** *Aeon* in your apps menu, or run `aeon` in a terminal.

A small round bubble appears. That's Aeon.

## 3. Talk to it
Say **"Aeon"**, then what you want. For example:
- "Aeon, what's the weather tomorrow?"
- "Aeon, open Spotify and play something chill."
- "Aeon, make a folder called Projects on my desktop."
- "Aeon, what's on my screen?"

Small questions get answered straight away. Bigger jobs go to the working
brain. You'll see each step in the Activity panel, and Aeon tells you when the job is done.

## 4. Tips
- Talk normally. You can interrupt it at any time by speaking.
- Say **"stop"** to cut it off, and **"go to sleep"** to make it stop listening.
- Click the bubble to open the chat window, where you can type instead of talking.
- Right-click the bubble to open the menu, which has **Settings** (this window) and Quit.

## 5. If something's wrong
- **It doesn't answer:** check that the Gemini key is saved, and that your microphone is the
  default input in your system sound settings.
- **"Claude not logged in":** add an Anthropic key here, or run `claude` once
  in a terminal and log in.
- Ask it: **"Aeon, are you working?"** It runs a self-check and tells you
  what's broken.
