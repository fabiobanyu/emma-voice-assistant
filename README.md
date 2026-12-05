<div align="center">

<img src="assets/emma-orb.gif" width="180" alt="Emma's animated orb"/>

# Emma

**A free, voice-first AI assistant for Windows, like Jarvis but for a student's budget.**

Say *"Hey Emma"*, talk naturally, and she opens your apps, plays the right song, finds your files, explains your screen,
or just listens when you need to vent.

![Python](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)
![Tests](https://img.shields.io/badge/tests-294%20passing-2ea44f)
![Cost](https://img.shields.io/badge/running%20cost-Rp0-success)
![License](https://img.shields.io/badge/license-MIT-blue)

</div>

---

## Why Emma?

Commercial assistants are either paid, cloud-locked, or don't understand an Indonesian student who mixes English and
Bahasa. Emma was built around four hard constraints:

| Constraint | How Emma meets it |
|---|---|
| **Free to run** | Gemini free tier (no billing attached) and local, open models for everything else |
| **Smart, not scripted** | Gemini hears the raw audio and chooses from **65 tools** through function calling |
| **No lag while gaming** | ~0.7% CPU when idle, ~1 GB RAM, and an overlay that hides itself in full-screen apps |
| **Private by default** | Wake word and voiceprint run offline, and no recordings are ever saved |

<div align="center">
<img src="assets/emma-states.png" width="720" alt="Orb states: idle, listening, thinking, speaking"/>
<br/><sub>The orb, rendered with NumPy into a click-through layered window: <b>idle · listening · thinking · speaking</b></sub>
</div>

## What she can do

| Area | Try saying… |
|---|---|
| 🎵 **Music & video** | "Putar *Hati-Hati di Jalan* di Spotify" · "Play Windah Basudara's live stream, or his newest video" |
| 🗂️ **Files & Windows** | "Cari folder capstone" · "Open my Downloads" · "Search Bluetooth in Windows" · "Open Wi-Fi settings" |
| 🧠 **Thinking help** | "Summarize what I copied" · "Translate the clipboard to English and copy it" · "Explain what's on my screen" |
| 📅 **Daily life** | "Briefing dong": time, weather, and to-dos · "Add a team meeting tomorrow at 3 PM to my calendar" |
| ⏱️ **Focus** | "Focus mode 25 minutes" · "Remind me to take a break in 30 minutes" · "Shut the PC down at midnight" |
| 🧹 **PC care** | "Scan my PC" · "Clean the junk files" · "Tidy up my Downloads folder" · "How much disk space is left?" |
| 🎮 **Modes** | Game mode (short answers, other apps turned down) · Sleep mode · Curhat mode (see below) |
| 💬 **Curhat mode** | "Aku mau curhat…": Emma listens patiently, remembers the story, and stays kind *and* honest |

👉 The full command list (in Indonesian) is in [`PERINTAH.md`](PERINTAH.md).

## How it works

```mermaid
flowchart LR
    MIC([🎙️ Mic]) --> VAD[Adaptive VAD<br/>hears whispers]
    VAD --> WAKE{Vosk offline<br/>Hey · Hai · Halo Emma}
    HOTKEY([⌨️ Ctrl+Alt+K]) --> REC
    WAKE --> REC[Record utterance]
    REC --> VP{Voiceprint<br/>is it the owner?}
    REC --> GEM[Gemini<br/>audio in → function calls]
    VP -- no --> DROP([ignored])
    GEM --> TOOLS[65 tools<br/>Spotify · YouTube · files · Windows · …]
    TOOLS -- data results --> GEM
    GEM --> TTS[Kokoro TTS<br/>sentence by sentence]
    TTS --> SPK([🔊 Speaker])
    GEM -.state.-> ORB[[Orb overlay]]
```

- **Wake word, offline.** Vosk listens with a tiny grammar (`hey/hi/hello/halo/okay + emma`). It only accepts a final
  result where the name follows a greeting with confidence ≥ 0.85, or "Emma" said on its own with confidence ≥ 0.95.
- **Voiceprint.** An x-vector from a 35-second enrollment. Other people, YouTube, and Discord voices are dropped
  before they cost any API quota. The check runs in parallel with Gemini, so it adds no delay for the owner.
- **One round trip.** The recorded audio goes straight to Gemini. No separate speech-to-text step.
- **Search, then pick.** For songs and videos that may be misheard, Gemini looks at the top results first and chooses
  the one that matches what you meant.
- **Model chain.** A fast model first; on a 429 (quota) or 503 (busy) error, Emma moves to a fallback model automatically.

## Engineering notes

Things that were measured rather than guessed:

- **Wake-word false triggers.** Accepting "Emma" anywhere fired on 56 of 80 YouTube/chat sentences. Requiring
  *greeting + name* with confidence brought that to **1 false trigger in 66 sentences**, while catching **36/36**
  real calls across 6 synthetic accents (`scripts/uji_wake.py`).
- **Memory: 1,675 MB → 1,010 MB.** OpenBLAS was reserving 363 MB for threads it never used, the Vosk model was
  loaded twice, and ONNX Runtime's memory pattern kept growing with every sentence. Fixing all three left
  speech speed unchanged (1.77 s vs 1.79 s per sentence). The investigation started from a real PC freeze.
- **Whispering at night.** A fixed loudness threshold missed quiet speech. An adaptive VAD now tracks the room's
  noise floor, and quiet audio is auto-gained before it reaches Gemini.
- **YouTube without an API key.** Results are parsed from the public page and ranked by title match,
  official/artist channel, and views. Covers, karaoke, and hour-long compilations are skipped unless asked for.
  This fixed "wrong video" picks caused by YouTube reshuffling its results.
- **Test-driven.** 294 tests with fakes for the mic, speaker, Gemini, Spotify, and Windows APIs.
  Every bug fix starts with a failing test.

## Tech stack

| Part | Tool |
|---|---|
| Brain | Google Gemini (`google-genai`, free tier, function calling, audio input) |
| Wake word & voiceprint | [Vosk](https://alphacephei.com/vosk/) small English model + speaker model |
| Voice | [Kokoro](https://github.com/thewh1teagle/kokoro-onnx) (ONNX), with Piper as a fallback |
| Audio | `sounddevice` (PortAudio), adaptive VAD, auto-gain |
| Music | Spotify Web API via `spotipy` (PKCE, no secret needed) |
| Weather | [Open-Meteo](https://open-meteo.com/) (no API key) |
| Overlay | Win32 layered window + NumPy renderer, excluded from screen capture |
| Tests | `pytest`, `pytest-asyncio` |

## Getting started

> Windows 10/11 and Python 3.11+. Everything below is free.

```powershell
git clone https://github.com/fabiobanyu/emma-voice-assistant.git
cd emma-voice-assistant
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env      # then paste your own Gemini API key from Google AI Studio
```

1. Download the models into `models/`:
   - [`vosk-model-small-en-us-0.15`](https://alphacephei.com/vosk/models) and `vosk-model-spk-0.4` from the same page
   - `kokoro-v1.0.fp16.onnx` and `voices-v1.0.bin` from the [kokoro-onnx model release](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.1)
2. *(Optional)* Enroll your voice: `python scripts/rekam_suara.py`, then talk freely for about 35 seconds.
3. *(Optional)* Connect Spotify: put a Client ID in `.env`, then run `python scripts/hubungkan_spotify.py`.
4. Run: `python -m jarvis.main`. To start with Windows: `python scripts/pasang_autostart.py`.

The full step-by-step guide (in Indonesian) is in [`docs/PANDUAN-SETUP.md`](docs/PANDUAN-SETUP.md).

| Hotkey | Action |
|---|---|
| `Ctrl+Alt+K` | Talk without the wake word |
| `Ctrl+Alt+J` | Sleep / wake |
| `Ctrl+Alt+G` | Game mode on / off |

## Project structure

```
jarvis/
├── main.py            # orchestrator: mic → wake → conversation, hotkeys, autostart greeting
├── conversation.py    # Gemini session, model chain, tool rounds, curhat mode
├── wakeword.py        # Vosk wake word + local "wake up" phrases
├── voiceprint.py      # owner verification (x-vectors)
├── recorder.py        # utterance recording with adaptive VAD
├── tools.py           # the 65 functions Gemini can call
├── youtube.py · spotify.py · pc.py · weather.py · …
└── overlay/           # the orb: renderer + layered window
scripts/               # diagnostics, enrollment, benchmarks, wake-word evaluation
tests/                 # 294 tests
```

## Privacy

- Your API key and Spotify token stay in `.env` and `.spotify_cache`. Both are git-ignored.
- The wake word and the voiceprint run **offline**. The voiceprint file stays on your PC.
- Audio is sent to Gemini only after the wake word (or hotkey), and **nothing is recorded to disk**.
- Notes, lists, presets, and contacts live in `Documents\Emma` on your machine.

## Bahasa Indonesia

Emma adalah asisten suara pribadi untuk Windows yang **gratis dijalankan** (Gemini free tier dan model lokal).
Panggil dengan *"Hey/Hai/Halo Emma"* atau tekan `Ctrl+Alt+K`, lalu bicara biasa. Emma hanya menanggapi suara pemiliknya,
memutar lagu dan video yang tepat meski judulnya salah ucap, mencari file di PC, mengatur Windows, dan bisa diajak
curhat dengan sabar. Panduan setup lengkap: [`docs/PANDUAN-SETUP.md`](docs/PANDUAN-SETUP.md) ·
daftar perintah: [`PERINTAH.md`](PERINTAH.md).

## Credits

Built by **[Fabio Banyu Cyto](https://github.com/fabiobanyu)**, a Data Science student, with AI pair programming.
Standing on the shoulders of Google Gemini, Vosk / Alpha Cephei, Kokoro & kokoro-onnx, Piper, openWakeWord,
Open-Meteo, and spotipy. Each model and library keeps its own license.

## License

Code is released under the [MIT License](LICENSE). Models are not included; download them from their official sources.
