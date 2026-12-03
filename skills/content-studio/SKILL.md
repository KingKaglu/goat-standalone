---
name: content-studio
description: Make content — still images (pictures, logos, thumbnails, wallpapers), background removal, short vertical videos (TikTok/Reels/Shorts) with voice-over and captions, and simple edits (trim, resize, convert). Use when the user says "make/draw/generate an image of…", "remove the background", "make a short video about…", "add captions", "convert this video", "make a thumbnail".
---
# Content studio

Everything here runs with free, local or free-tier tools. Never tell the user to pay or
upgrade. Installing a tool is a change to their computer: ask once, naming the exact
command ("I need to install ffmpeg with `winget install Gyan.FFmpeg` — OK?"), then go on.
Aeon itself needs no Python, so `python`/`pip` may be missing: if a step needs them, ask to
install Python first (Windows: `winget install Python.Python.3.13`; Linux: the distro's
`python3-pip`). Save results in the workspace folder `content/` unless the user names a place, then
open the result for them and say in one line what you made.

## Images
1. Expand the short request into a rich English prompt (subject, style, light,
   composition). Phone/TikTok = 9:16, YouTube thumbnail = 16:9, logo/avatar = 1:1.
2. Engines, in order:
   - Free web: `https://image.pollinations.ai/prompt/<url-encoded prompt>?width=W&height=H&nologo=true`
     — download with curl or Python, check the file is a real image (> 10 KB).
   - Local, if the user wants offline/unlimited: stable-diffusion.cpp release binary
     (github.com/leejet/stable-diffusion.cpp) with an SDXL-Turbo GGUF model; ~1-3 min on CPU.
   - Gemini image models only if a Gemini key is set and the request is an edit of
     their own photo.
3. Look at the image (Read renders it) before saying it's done; regenerate once if it's
   clearly wrong.

## Remove a background
`python -m pip install --user "rembg[cpu]"` (ask first), then
`rembg i input.png output.png`. Result is a transparent PNG; open it.

## Short vertical video (30-60 s)
1. Write a script: hook in the first sentence, 5-8 short sentences, plain words.
2. Voice-over: `edge-tts --voice en-US-AvaNeural --text "<script>" --write-media voice.mp3
   --write-subtitles voice.vtt` (`pip install edge-tts`; Georgian: `ka-GE-EkaNeural`).
3. Visuals: one image per sentence (Images above, 9:16), or the user's own clips.
4. Assemble with ffmpeg (install if missing): each image shown for its sentence's length
   with a slow zoom (`zoompan`), the voice track, burned-in captions from the .vtt
   (`subtitles=` filter, large bold white text with a dark outline, lower third),
   1080x1920, 30 fps, H.264 + AAC, loudness `loudnorm=I=-14`.
5. Watch-check: extract 3 frames (`ffmpeg -ss … -frames:v 1`) and Read them; confirm
   duration with ffprobe. Then open the video.
Posting to a social network is an outward action: ask before uploading anything.

## Quick edits
- Trim: `ffmpeg -ss START -to END -i in.mp4 -c copy out.mp4`
- Resize to 9:16: `ffmpeg -i in.mp4 -vf "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920" out.mp4`
- Convert: `ffmpeg -i in.mov out.mp4`; images with Pillow.

When a procedure here worked well for something new, extend this skill (see skill-creator).
