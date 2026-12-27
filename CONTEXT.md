# TabiJP — Agent Handoff & Project Context

Read this file first when starting a **Remote (Cloud)** conversation on `wallkey/tabijp`.

---

## 1. Learner Profile & Goal
- **Level:** Early Beginner (**Pre-N5**). Knows some Hiragana and Katakana, has Japanese keyboard set up, recognizes common kanji (`水`, `駅`), and knows basic survival phrases (`すみません`, `いくらですか`, topic marker `は`, question marker `か`).
- **Main Goal:** Practical **travel and everyday conversation** in Japan.
- **Primary Study Device:** **iPhone (iOS)** — also uses **Duolingo**, and wants to solve forgetting previous lessons and locking in personal mistakes.
- **Priority Focus Areas (from initial 5-minute level check):**
  1. Ordering pattern: `[Item] を ください` / `おねがいします` (vs. `〜ですか`)
  2. Direct object particle `を` vs. destination particle `に`
  3. Question word order: `[Place] は どこ ですか？` (place first!)
  4. Polite verb endings: `〜ます` (present/future) · `〜ました` (past) · `〜たい です` (want to)
  5. Katakana sign & menu fluency

---

## 2. Live App, Repo & Google Sheet
- **Live iPhone Web App (GitHub Pages):** `https://wallkey.github.io/tabijp/`
- **GitHub Repo:** `https://github.com/wallkey/tabijp` (branch: `main`, `.nojekyll` enabled)
- **Private Google Sheet (`TabiJP Mistake Log`):**
  - **Spreadsheet ID:** `1zdZd3JV8DSFPBDHhznWsGrMZSF10zBopcUy7q8jtyOk`
  - **URL:** `https://docs.google.com/spreadsheets/d/1zdZd3JV8DSFPBDHhznWsGrMZSF10zBopcUy7q8jtyOk/edit`
  - **Tab:** `Mistakes`
  - **Columns (`A:G`):** `Date` | `English Prompt` | `What I Wrote` | `Correct Japanese` | `Romaji` | `Why / Tip` | `Status` (`Active` / `Mastered`)

---

## 3. Repository Structure
- `index.html` — Self-contained mobile-first iPhone SRS & Mistake Trainer (**TabiJP v4**):
  - **Review (SRS):** SM-2 style spaced repetition flashcards (5 travel packs, 36 base cards) with Romaji/Kanji toggles, native `.m4a` playback (`1.0x` & `0.75x`), and **"You wrote" vs. "Correct"** mistake contrast.
  - **Mistakes:** Auto-synced from `mistakes.json` (pulled from Google Sheets), direct **📊 Sheet** link, and quick **＋ Add** modal on iPhone.
  - **Travel Packs:** 5 toggleable packs (*My First Fixes*, *Café & Restaurant*, *Katakana Signs & Menus*, *Station/Hotel/Shopping*, *Core Verbs & Wants*).
  - **Quick Drills:** `🎙️ Speak` (pronunciation scorer), `は・を・に` (particles), `Order` (word-order tile builder), and `Katakana` (speed tap).
- `mistakes.json` — JSON feed fetched live by `index.html` on every load (with `cache: "no-store"`).
- `mistakes.md` — Human-readable Markdown mirror of the Google Sheet Mistake Log.
- `roadmap.md` — 4-stage travel study plan and 5–10 min daily iPhone routine.
- `mistakes_tool.py` — Sync & Mistake Recorder CLI (`sync`, `add`, `list`, `import-csv`, `--push`).
- `audio/jp_01.m4a` … `audio/jp_40.m4a` + `audio/manifest.json` — Verified AAC `.m4a` Japanese voice clips (originally rendered via macOS `say -v Kyoko`).

---

## 4. Important Cloud / iOS Technical Notes
1. **Generating new Japanese audio in a Linux Cloud VM:**
   - `mistakes_tool.py` currently uses macOS `say -v Kyoko` + `afconvert`, which won't exist on a Linux Remote Agent VM.
   - In the cloud VM, generate new `.m4a`/`.mp3` Japanese voice clips using `edge-tts` (`ja-JP-NanamiNeural` — free, super natural!), `gTTS`, or Gemini TTS, and register the new clip path in `audio/manifest.json` and `mistakes.json`.
2. **iOS Mic / Pronunciation Check Status (v5):**
   - iOS WebKit's `webkitSpeechRecognition` (used by Safari *and* Chrome on iPhone) often only works once per page load — a platform bug.
   - **v5 fix:** `🎙️` now uses **`MediaRecorder` (`audio/mp4` on iOS) + Gemini Pronunciation Coach** when a Gemini API key is saved in ⚙️ Settings (stored in `localStorage` key `tabijp_gemini_key`, never in backups). Mic tracks are stopped after every take so recording works repeatedly. Gemini (`gemini-helium`, Interactions API `v1beta`, `store:false`, JSON schema output) returns `heard_kana`, `heard_text`, `score`, `issues[]`, `summary`; the local kana diff is still shown. "▶️ My take" replays the recording.
   - Without a key, it falls back to the old `webkitSpeechRecognition` path; the **iPhone Keyboard 🎤 Dictation** box in `Drills → 🎙️ Speak` remains as a fallback.
3. **Sync Workflow:**
   - When the user says **"sync my mistakes"** or drops a **Duolingo screenshot**:
     1. Explain *why* the Japanese pattern works.
     2. Append to Google Sheet `1zdZd3JV8DSFPBDHhznWsGrMZSF10zBopcUy7q8jtyOk` (`Mistakes!A1`).
     3. Regenerate `mistakes.json`, `mistakes.md`, and any missing audio clip in `audio/`.
     4. Commit and push to `origin main` (GitHub Pages deploys in ~30s).
