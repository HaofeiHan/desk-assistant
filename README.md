# Desk Assistant

A private, personal assistant that turns a **Raspberry Pi 4B + 7" touchscreen** into a small "room" on your desk.
It keeps your schedule and tasks, learns how long things *really* take you, and reminds you before it's too late.
Everything runs on the Pi, including an optional small language model (Qwen2.5 via Ollama). It works with no internet and no AI account.

**Co-authored by Haofei Han ([@HaofeiHan](https://github.com/HaofeiHan)) and Claude (Anthropic).** See [Attribution](#attribution).

Course project for *Small Devices, Large Models* (PSAM 5600, Parsons, Fall 2026). Topic tag: `sldllm-f26`.

| Night | Day |
|---|---|
| ![Home screen at night](docs/home.png) | ![Home screen by day](docs/home-day.png) |

---

## What it does

The home screen is a hand-drawn room. Each object is a feature; tap it to open its page. The sky outside the window
follows the time of day and the wall turns dark at night.

| Object | Page | What it does |
|---|---|---|
| Wall calendar | **Schedule** | Month view with today circled and dots on busy days. Add, edit and delete events on the touchscreen. |
| Corkboard | **Tasks** | Sticky notes (random colour per task) for your next tasks. Type a sentence like *"essay by Fri, 2 hours"*; it becomes a task after you confirm. |
| Desk clock | **Timer** | Shows the time. Tap it to count up on a task, or count down 5–120 min (− / + in 5-min steps), with or without a task. A chime plays when a countdown ends. Time spent on a task becomes history for estimates. |
| Desk lamp | **Assistant** | Chat about your schedule, tasks and estimates. Glows when it has a reminder for you. |
| Monitor | **Device** | Temperature, CPU, memory, network, power (undervoltage) and uptime of the Pi. |
| Filing cabinet | **About you** | A short, editable list of things you told it about yourself. |

The plant, book box, window and wall clock (with live hands) are decoration. A grid layout is one tap away if the room is too slow.

| Tasks and estimates | Timer |
|---|---|
| ![Tasks page](docs/tasks.png) | ![Timer page](docs/timer.png) |
| **Assistant with the on-screen keyboard** | **Adding an event on the Pi** |
| ![Assistant and keyboard](docs/keyboard.png) | ![Event editor](docs/schedule-editor.png) |

### A UI made for this project only

The interface does not come from a UI library, template or component kit. There is no framework and no CSS library:
one hand-written stylesheet (`static/css/style.css`) and plain JavaScript modules, with no CDN and nothing downloaded at
run time. It was designed for this one screen (1024×600, touch only) and for one person.

- **The room is my mental picture of the features.** When I imagine my schedule, tasks and timer as real things, they
  are a calendar on the wall, sticky notes on a corkboard and a clock on my desk. I chose each object, its place in the
  room, and what it opens. At the final presentation the instructor asked whether this UI came from a library; it did
  not, and this personal layout is part of what the project is about.
- **The drawing is generated, the behaviour is built.** The room picture and the sticky notes were generated with ChatGPT
  from my prompts (see [Attribution](#attribution)). Everything that moves or changes is drawn in code on top of it:
  the sky follows the time of day, the wall clock and calendar are live, each task gets a sticky note with its own
  colour, the desk clock shows the timer, and the lamp lights up when there is a reminder.
- **Custom pieces instead of stock widgets:** an on-screen keyboard written for this screen (English plus offline pinyin
  Chinese, since the kiosk has no system keyboard), a touch-sized event editor with no text typing needed for dates and
  times, and a timer with large − / + buttons.

### The core idea: the code does the math, language is optional

People underestimate how long tasks take (the *planning fallacy*). This device corrects your guesses with **your own history**:

- Every task you time *and* gave a guess for records *actual ÷ your guess*. (A countdown without a task records nothing.)
- After **3 or more** finished, timed tasks, new estimates are multiplied by the **median** of those ratios
  (median so one bad day doesn't dominate; limited to 0.5×–3×; rounded to 5 minutes).
- Reminders are plain rules: *"Class at 15:00 is in 2 h. 'Essay' takes you about 1 h 25 min, start now and you'll have 35 min to spare."*
  No reminders 23:00–07:00, none while a timer runs; "In 30 min" and "Stop these" always work.

No number shown on screen comes from a language model. A language model, if connected, only rephrases answers whose facts
were computed by code, and any reply that contains a number it wasn't given is thrown away. Without one, the assistant
uses rule-based replies and says so ("Offline rules").

---

## Proposal vs. final project

The midterm pitch (Week 7) was **Desk Monster**: a gamified to-do list where finishing tasks fed a virtual pet, with a
small LLM (~1B, llama.cpp) running on the Pi for the pet's personality.

In late November I changed direction. Desk Monster felt too common: many, many apps already do exactly the same thing,
and nothing about it showed what a small Linux device can do that a phone app can't. So I turned it into an assistant that
**serves only me**. It is shaped by my own habits (how long my tasks really take, what I told it about myself), and its
interface follows the picture in my head: when I imagine each feature as a real object in a room, it looks like this
screen. A dedicated, always-on device on my desk, with my data kept on it, is what makes that possible.

| Proposal objective | Status | Notes |
|---|---|---|
| To-do list on a small Linux device with a screen | **Done** | Tasks page + corkboard on a 1024×600 touch kiosk. |
| Estimate task durations from my past completion history | **Done** | Median-ratio correction, ≥3 records, computed in code. |
| Break big tasks into steps | **Done** | The local model writes the steps; rule templates take over if it is slow, off, or invents numbers. |
| Built-in count-up timer that logs actual time (no pressure, no countdown) | **Done, then extended** | Count-up is still how time is logged. I added an optional countdown (5–120 min, task optional) after using it: sometimes I want a fixed focus block. It is opt-in, overtime keeps counting instead of failing you, and only task time is recorded. |
| Natural-language task capture | **Done** | Dates and durations are read by rules, in English and Chinese (*"tomorrow"*, *"next Wed"*, *"in 3 days"*, *"end of the month"*, *"the 15th"*, *"3-4 hours"*, *"明天"*, *"周末"*, *"15号"*); the local model only tidies the title. |
| Virtual pet + points economy | **Dropped** | Replaced by the personal-assistant direction. |
| On-device LLM (~1B via llama.cpp) | **Done (Ollama)** | Qwen2.5 1.5B (or 0.5B) runs on the Pi through Ollama, no account or key. It tidies task titles and breaks tasks into steps; times and numbers still come from code. Instant rules take over if it is slow or off. |
| Voice input | **Dropped** | No microphone. Replaced by a custom on-screen keyboard (English + pinyin Chinese, fully offline). |
| — | **Added** | Schedule with on-device editing, proactive reminders, "About you" memory, device status page, chimes through the screen's speaker (countdown end, task done) with a mute switch. |

---

## How it's built

```
Raspberry Pi OS Lite (64-bit, Debian 13)
 ├─ systemd: desk-assistant.service ── python3 app.py (Flask JSON API, SQLite, profile.md)
 ├─ systemd: ollama.service ── Qwen2.5 1.5B on 127.0.0.1:11434 (optional, local only)
 └─ tty1 autologin ── cage (Wayland kiosk compositor) ── Chromium --kiosk  http://127.0.0.1:5000/?kiosk=1
                                                          └─ static/ (vanilla JS, hand-drawn room, on-screen keyboard; no CDN)
```

```
app.py              Flask app: every /api route
core/logic.py       parsing, estimates, reminder rules (all the numbers)
core/brain.py       assistant replies: rule-based, or an LLM rephrasing code-computed facts; number check; timeouts
core/db.py          SQLite (tasks, events, chat, settings)
core/profile.py     "About you" = data/profile.md, one line per fact
core/ics.py         optional read-only iCalendar import (stdlib only)
core/device.py      temperature, CPU, memory, network, power from /sys and vcgencmd
static/js/          main (shell/router), scene (room + live overlays), pages, keyboard (on-screen keyboard)
static/img/         room layers and sticky notes, built by tools/build_room.py from art/src
static/fonts/       Patrick Hand handwriting font (OFL), served locally
static/data/        pinyin.json (offline pinyin dictionary, built by tools/build_pinyin.py)
deploy/             install.sh (one-shot Pi setup), kiosk.sh (Chromium launcher), setup_ollama.sh (local model),
                    setup_audio.sh (sound to the HDMI speaker)
tests/              pytest: parsing, estimates, reminders, all API routes
```

Linux pieces worth knowing: the backend is a **systemd** service; the screen is a **console autologin** on tty1 that starts
**cage**, a minimal Wayland compositor, which runs Chromium in kiosk mode; power problems are read from
`vcgencmd get_throttled`; temperature from `/sys/class/thermal`. Static files are served with `Cache-Control: no-store`
and the kiosk clears Chromium's cache at start, so an update always shows up after a reboot.

---

## Run it

### On a laptop (no Pi needed)

```bash
pip install -r requirements.txt      # only Flask
python3 app.py                       # open http://127.0.0.1:5000  (add ?osk=1 to see the on-screen keyboard)
```

### On the Pi (Raspberry Pi OS Lite or Desktop, 64-bit)

```bash
ssh <user>@<pi-ip>
git clone <this repository's URL> ~/desk-assistant   # or copy a zip of it over with scp and unzip
bash ~/desk-assistant/deploy/install.sh              # installs packages + systemd service + kiosk
sudo reboot
```

Updating later: `git pull` (or `unzip -o` a new zip), then `sudo reboot`. Your data in `data/` is kept.

Troubleshooting: `curl -s 127.0.0.1:5000/api/state | head -c 200` (backend), `journalctl -u desk-assistant -f` (backend log),
`cat /tmp/desk-assistant-kiosk.log` (browser log), `vcgencmd get_throttled` (anything but `0x0` means the power supply dipped).

First start loads **sample data** marked "Sample". Clear it on the Device page.

### Optional: a language model on the Pi (Ollama)

At home, with internet (downloads about 1.5 GB once):

```bash
bash ~/desk-assistant/deploy/setup_ollama.sh            # installs Ollama, pulls qwen2.5:0.5b + 1.5b, speed test, switches over
bash ~/desk-assistant/deploy/setup_ollama.sh qwen2.5:0.5b   # use the smaller, faster model instead
```

After that it needs no internet. A Raspberry Pi 4 (4 GB) is slow for language models, so the model is only used where rules
are weakest (cleaning up task titles, breaking tasks into steps); chat answers stay instant. The waiting time, the length of
answers and which features use the model are set in `.env` (`LLM_TIMEOUT`, `LLM_MAX_TOKENS`, `LLM_USE`). Ollama listens only
on `127.0.0.1`; don't expose it to the network. The Device page shows the model, how long the last answer took, and how many
answers were thrown away for made-up numbers.

### Sound through the screen's speaker

The 7" screen plays sound over HDMI. Chimes are synthesised in the browser (WebAudio), so there are no audio files.

```bash
bash ~/desk-assistant/deploy/setup_audio.sh            # default output = vc4hdmi0, plays a test beep
bash ~/desk-assistant/deploy/setup_audio.sh vc4hdmi1   # if the screen is on the other HDMI port
sudo reboot                                            # the kiosk restarts with sound; then Device > Test chime
```

The Device page has a mute switch.

### Optional settings (`.env`)

Copy `.env.example` to `.env`. **`.env` is git-ignored; never commit it.**

```
LLM_PROVIDER=mock            # mock | ollama | anthropic | openai_compat
LLM_MODEL=                   # e.g. qwen2.5:1.5b for ollama
LLM_API_KEY=                 # only for anthropic / a hosted openai_compat server (ollama needs none)
LLM_USE=capture,breakdown    # which features use the model
ICS_URL=                     # optional read-only calendar feed; events added on the Pi work without it
```

---

## Testing

```bash
pip install pytest && python3 -m pytest -q     # 48 tests
```

- **Automated (pytest):** English and Chinese parsing, estimate correction, reminder rules, every API route, event add/edit/delete,
  sample-data clearing, countdown (limits, extend, overtime, with and without a task, time recorded), sound switch,
  offline fallback when the LLM server is unreachable, and a fake local model server that answers
  well, too slowly (falls back to rules) or with made-up numbers (answer thrown away).
- **Automated (Playwright, headless Chromium at 1024×600 with touch):** typing on the on-screen keyboard, sending a chat,
  pinyin input, adding/editing/deleting an event, tap targets of every object in the room, Timer page (− / +, countdown
  with a task, time's-up dialog, Done), mute switch.
- **On the Pi (by hand):** kiosk starts on boot, touch input on every page, on-screen keyboard, adding and editing events,
  timer, clearing sample data, HDMI speaker output (`speaker-test`), and the local model: Qwen2.5 1.5B generated about
  3.7 tokens/s (0.5B about 8.7 tokens/s); in use, reading a task takes about 3–5 s and a breakdown about 5–10 s.
  `vcgencmd get_throttled` stayed `0x0` (no undervoltage) with the model running.
- **Demo day (on campus):** the Pi had no network there. The app is built to run fully offline; the day also showed the
  limits listed below.

### Known limits

- **The clock needs the network.** The Pi has no battery-backed clock. Offline, it continues from the time it last saved,
  so after a night switched off the date was wrong on campus. Fix by hand: `sudo timedatectl set-ntp false` then
  `sudo timedatectl set-time "YYYY-MM-DD HH:MM:SS"` (a USB keyboard and `Ctrl+Alt+F2` give a console). A small RTC
  battery module would solve it.
- **Campus Wi-Fi.** The Pi stores the school network by name and password, but it did not connect there (the network may
  need a username login or a sign-in page). Everything kept working offline; only the "Online" chip and SSH from my laptop
  were lost.
- **No shutdown button on screen.** Shutting down safely needs SSH or a USB keyboard (`sudo shutdown now`). Pulling the
  power usually survives, but can damage the SD card.
- **One correction factor for everything.** Estimates use one ratio for all tasks; writing and errands are not told apart.
  It needs 3 timed tasks before it corrects anything.
- **Small model, small understanding.** Qwen2.5 1.5B is slow on a Pi 4 and makes mistakes, which is why it never decides
  numbers. Offline rules understand common phrasings, not everything.
- Events added on the Pi don't repeat; the optional ICS reader handles daily/weekly repeats only.
- Only the home room is hand-drawn; the detail pages still use the earlier dark style.

---

## Ethics and policy

- **Data stays on the device.** Tasks, schedule, chat and "About you" live in `data/` on the SD card (git-ignored).
  The default model runs on the Pi, so nothing is uploaded. The code can also talk to a hosted model (`.env`); in that
  case only the facts needed for one answer are sent. I did not use one in the final version.
- **It only remembers what you tell it.** "About you" stores lines you typed or explicitly confirmed. It does not infer
  traits from your behaviour. Every line can be edited or deleted, and deleting means forgotten.
- **No invented numbers.** Estimates and times come from code, so a language model can't make up a deadline. Sample data is
  labelled so the demo never pretends to know you.
- **Gentle by design.** Count-up is the default; the countdown is opt-in and never "fails" you (overtime just keeps
  counting). Reminders stop at night, wait while you work, and can be muted; chimes have a mute switch.
- **Access to models is a policy question.** I first tried a low-cost cloud model (Qwen via Alibaba Cloud Model Studio).
  Creating an API key required uploading government ID, which I declined for a class project. Cheap cloud access often
  costs identity data instead of money. Running the same family of model (Qwen2.5, Apache-2.0) on the Pi with Ollama needs
  no account at all, and nothing I type leaves the device. The trade-off is speed: a 4 GB Pi 4 takes seconds to tens of
  seconds per answer, so the model is used only where it helps most.
- **Credentials.** API keys and calendar links stay in `.env` (git-ignored). `tools/check_secrets.sh` scans the repo
  before pushing.

---

## Attribution

All code and documentation in this repository were co-authored by **Haofei Han** and **Claude** (Anthropic), used through
claude.ai, mainly Claude Sonnet 5.5 and Claude Opus 5.5.

- **Haofei Han:** concept and pivot, requirements, interface and interaction decisions (room layout, English UI, wall
  calendar, desk clock, Pi-only schedule, no Google account, no ID upload), hardware setup and wiring, flashing and
  deploying the Pi, testing on the device, reviewing the code.
- **Claude:** most of the code, tests and documentation; Linux deployment scripts; step-by-step setup guidance;
  research on Pi kiosk setup and model options. Claude's suggestions were checked on the real device and changed when wrong.

Commits made with Claude carry a `Co-Authored-By: Claude …` trailer.

**Artwork.** The room illustration and the four sticky notes (`art/src/`) were generated with **ChatGPT** (OpenAI image
generation) from my prompts and sketches of the layout. I iterated on them in ChatGPT, including a cut-out
version with a transparent wall and window. `tools/build_room.py` (written with Claude) then erases the baked-in clock
hands and calendar grid, widens the canvas and recolours the wall for daytime. Everything that changes is drawn live in
code on top of the picture: the sky outside the window (by time of day), clock hands, the month calendar, notes text,
the desk clock, the monitor and the labels.

Third-party: Flask (BSD-3), SQLite (public domain), cage (MIT), Chromium, Noto CJK fonts (OFL), Patrick Hand font by
Patrick Wagesreiter (OFL 1.1, `static/fonts/OFL-PatrickHand.txt`), Ollama (MIT),
Qwen2.5 0.5B/1.5B models by the Qwen team, Alibaba Cloud (Apache-2.0; downloaded on the Pi, not included in this repository). The pinyin dictionary in
`static/data/pinyin.json` is derived from word frequencies in jieba (MIT) and readings from pypinyin (MIT).

## Bibliography

- Kahneman, D., & Tversky, A. (1979). Intuitive prediction: Biases and corrective procedures. *TIMS Studies in Management Science, 12*, 313–327.
- Buehler, R., Griffin, D., & Ross, M. (1994). Exploring the "planning fallacy": Why people underestimate their task completion times. *Journal of Personality and Social Psychology, 67*(3), 366–381.
- Flyvbjerg, B. (2006). From Nobel Prize to project management: Getting risks right. *Project Management Journal, 37*(3), 5–15. (reference-class forecasting)
- Desruisseaux, B. (Ed.). (2009). *Internet Calendaring and Scheduling Core Object Specification (iCalendar)*, RFC 5545. IETF.
- Raspberry Pi Ltd. *Raspberry Pi documentation* (OS, `vcgencmd`, power supply). https://www.raspberrypi.com/documentation/
- cage: a Wayland kiosk. https://github.com/cage-kiosk/cage
- Flask documentation. https://flask.palletsprojects.com/
- jieba Chinese text segmentation. https://github.com/fxsjy/jieba — pypinyin. https://github.com/mozillazg/python-pinyin
- Playwright. https://playwright.dev/ — pytest. https://docs.pytest.org/
- Qwen Team. (2024). *Qwen2.5 Technical Report.* arXiv:2412.15115.
- *An Evaluation of LLMs Inference on Popular Single-board Computers* (2025). arXiv:2511.07425. (Pi 4 runs models up to about 1.5B)
- Ollama. https://ollama.com/ — https://github.com/ollama/ollama
- Alibaba Cloud. *Model Studio: Make your first API call to Qwen.* https://www.alibabacloud.com/help/en/model-studio/first-api-call-to-qwen

## License

MIT, see [LICENSE](LICENSE).
