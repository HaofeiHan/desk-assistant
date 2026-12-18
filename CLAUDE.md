# CLAUDE.md — working on Desk Assistant

Bootstrap/harness file for AI co-development sessions. Read this before changing anything.

## What this is
A personal assistant kiosk for a Raspberry Pi 4B + ROADOM 7" touchscreen (1024×600, single-finger touch, no mic).
Flask JSON API + vanilla-JS single-page UI. Runs fully offline. Owner: Haofei Han (@HaofeiHan).

## Hard rules
1. **Numbers come from code, never from a language model.** Estimates, durations, times, reminder timing live in
   `core/logic.py`. `core/brain.py` may only rephrase facts it is given; `numbers_ok()` throws away any model answer
   containing a number it wasn't given. Keep that check on every new model call.
   The local model (Ollama, Qwen2.5 on 127.0.0.1:11434) is slow on a Pi 4: use it only via `uses(cfg, feature)`.
2. **"About you" stores only what the user typed or explicitly confirmed.** Never write inferred traits to `data/profile.md`.
3. **No secrets in the repo.** API keys and calendar URLs live in `.env` (git-ignored). Run `tools/check_secrets.sh` before pushing.
4. **Offline first.** No CDN, no remote fonts (Patrick Hand is served from `static/fonts`), no external requests from the page. Every LLM call needs a rule-based fallback.
5. **Sample data must be labelled** (`source='sample'`) and removable with one tap.
6. **UI is English**; input parsing accepts English and Chinese. The on-screen keyboard defaults to English.
7. Fixed 1024×600 stage. Touch targets ≥ 44 px. No hover-only interactions. Check nothing covers another object's tap area.

## Layout of the home room (static/js/scene.js)
The room is a picture in layers: `wall_day|night.png` → live sky in the window → `room.png` (objects, transparent wall
and glass) → live SVG overlays. The SVG viewBox `-86 0 1844 900` is the source drawing's pixel space, so overlay
coordinates match `art/src/room_cutout.png`. Regenerate the PNGs with `tools/build_room.py`; never hand-edit static/img.
Wall: window (decor, sky by hour), wall clock (decor, live hands), **wall calendar → schedule**, **corkboard → tasks**.
Desk, left to right: plant (decor), **desk clock → Timer page** (count up on a task / countdown 5–120 min, task optional), **lamp → assistant**, **monitor + mini Pi → device**, book box (decor).
Right of desk: **filing cabinet → About you**. Glows must have `pointer-events="none"`. Desk labels sit close together:
keep their text short (no task titles in the Timer label).

## Timer and sound
Countdown state lives in the `countdown` setting (start, dur_sec, task_id); a countdown with a task also runs that task's own
timer, which is what records time. Never record time for a countdown without a task. Chimes: `static/js/sound.js`
(WebAudio, no files); respect `state.sound`. The kiosk runs Chromium with `--autoplay-policy=no-user-gesture-required`.

## Commands
```bash
python3 app.py                          # dev server on 127.0.0.1:5000 (add ?osk=1 for the on-screen keyboard, ?hour=21 to force night)
python3 -m pytest -q                    # must stay green
DATA_DIR=/tmp/x PORT=5055 python3 app.py   # throwaway data for UI tests
python3 tools/build_pinyin.py           # only to regenerate static/data/pinyin.json (needs jieba + pypinyin)
python3 tools/build_room.py             # only to regenerate static/img from art/src (needs pillow, numpy, opencv)
bash tools/check_secrets.sh             # before every push
```

## On the Pi
Raspberry Pi 4B, Pi OS Lite 64-bit (Trixie); connect with `ssh <user>@<pi-ip>`. Backend: `systemctl status desk-assistant`.
Kiosk: tty1 autologin → `cage` → `deploy/kiosk.sh` → Chromium. Logs: `journalctl -u desk-assistant -f`, `/tmp/desk-assistant-kiosk.log`.
Power: `vcgencmd get_throttled` must be `0x0`.

## When you change things
- Add or update a test in `tests/` for any logic or API change.
- Screenshot affected pages at 1024×600 (Playwright) and look at them before calling it done.
- Keep the README's "Proposal vs. final project" table honest.
- Commits co-written with Claude end with a `Co-Authored-By: Claude <model> <noreply@anthropic.com>` trailer.
