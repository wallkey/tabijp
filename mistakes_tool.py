#!/usr/bin/env python3
"""
TabiJP Mistake Recorder & Google Sheets Sync Programme.

Records Japanese study mistakes ("What I wrote" vs. "Correct Japanese"),
syncs with your private Google Sheet ("TabiJP Mistake Log"), generates
native macOS Kyoko (.m4a) audio clips for iPhone, updates mistakes.json
and mistakes.md, and optionally pushes updates live to GitHub Pages.

Usage:
  python3 mistakes_tool.py sync [--no-audio] [--push]
  python3 mistakes_tool.py add [--prompt ...] [--wrong ...] [--correct ...] [--romaji ...] [--tip ...] [--push]
  python3 mistakes_tool.py list
  python3 mistakes_tool.py import-csv path/to/mistakes.csv [--no-audio] [--push]
"""

import argparse
import csv
import datetime
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
AUDIO_DIR = os.path.join(BASE_DIR, "audio")
MISTAKES_JSON = os.path.join(BASE_DIR, "mistakes.json")
MISTAKES_MD = os.path.join(BASE_DIR, "mistakes.md")
MANIFEST_JSON = os.path.join(AUDIO_DIR, "manifest.json")

SPREADSHEET_ID = "1zdZd3JV8DSFPBDHhznWsGrMZSF10zBopcUy7q8jtyOk"
SPREADSHEET_URL = f"https://docs.google.com/spreadsheets/d/{SPREADSHEET_ID}/edit"
SHEET_TAB = "Mistakes"

# Map the 4 original level-check prompts to existing base card IDs & verified clips
LEGACY_ID_MAP = {
    "Excuse me, water please.": "fix_water",
    "I eat sushi.": "fix_sushi",
    "Where is the station?": "fix_station",
    "I want to go to Japan.": "fix_japan",
}

LEGACY_AUDIO_MAP = {
    "fix_water": "audio/jp_01.m4a",
    "fix_sushi": "audio/jp_02.m4a",
    "fix_station": "audio/jp_03.m4a",
    "fix_japan": "audio/jp_04.m4a",
}


def stable_id(prompt: str, correct_ja: str) -> str:
    if prompt in LEGACY_ID_MAP:
        return LEGACY_ID_MAP[prompt]
    digest = hashlib.sha1(f"{prompt}|{correct_ja}".encode("utf-8")).hexdigest()[:10]
    return f"sheet_{digest}"


def load_audio_manifest() -> dict:
    if os.path.exists(MANIFEST_JSON):
        try:
            with open(MANIFEST_JSON, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_audio_manifest(manifest: dict) -> None:
    os.makedirs(AUDIO_DIR, exist_ok=True)
    with open(MANIFEST_JSON, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)


def clean_audio_text(ja: str) -> str:
    # Remove learner spaces so macOS Kyoko pronounces smoothly
    return "".join(ja.split())


def ensure_audio_clip(ja: str, manifest: dict, generate_audio: bool = True) -> str:
    audio_text = clean_audio_text(ja)
    if not audio_text:
        return ""
    # Reuse existing verified clip if already in manifest and non-empty
    if audio_text in manifest:
        existing_path = os.path.join(BASE_DIR, manifest[audio_text])
        if os.path.exists(existing_path) and os.path.getsize(existing_path) > 1500:
            return manifest[audio_text]

    if not generate_audio:
        return ""

    if not shutil.which("say") or not shutil.which("afconvert"):
        return ""

    os.makedirs(AUDIO_DIR, exist_ok=True)
    digest = hashlib.sha1(audio_text.encode("utf-8")).hexdigest()[:8]
    rel_path = f"audio/m_{digest}.m4a"
    out_path = os.path.join(BASE_DIR, rel_path)

    if os.path.exists(out_path) and os.path.getsize(out_path) > 1500:
        manifest[audio_text] = rel_path
        return rel_path

    with tempfile.TemporaryDirectory() as tmp:
        aiff_path = os.path.join(tmp, f"m_{digest}.aiff")
        r1 = subprocess.run(
            ["say", "-v", "Kyoko", "-r", "165", "-o", aiff_path, audio_text],
            capture_output=True,
            text=True,
        )
        if r1.returncode != 0 or not os.path.exists(aiff_path) or os.path.getsize(aiff_path) < 2000:
            print(f"[warn] Could not render Kyoko audio for: {audio_text}", file=sys.stderr)
            return ""
        r2 = subprocess.run(
            ["afconvert", "-f", "m4af", "-d", "aac", "-b", "48000", aiff_path, out_path],
            capture_output=True,
            text=True,
        )
        if r2.returncode != 0 or not os.path.exists(out_path) or os.path.getsize(out_path) < 1500:
            print(f"[warn] afconvert failed for: {audio_text}", file=sys.stderr)
            return ""

    manifest[audio_text] = rel_path
    print(f"[audio] Generated {rel_path} for {audio_text}")
    return rel_path


def rows_to_records(rows: list, generate_audio: bool = True) -> list:
    if not rows:
        return []
    manifest = load_audio_manifest()
    records = []

    # Skip header row if first row matches expected column name
    start_idx = 1 if rows and rows[0] and str(rows[0][0]).strip().lower() == "date" else 0
    for row in rows[start_idx:]:
        padded = list(row) + [""] * (7 - len(row))
        date_str, prompt, wrong, correct_ja, romaji, tip, status = [str(c).strip() for c in padded[:7]]
        if not prompt and not correct_ja:
            continue
        if not date_str:
            date_str = datetime.date.today().isoformat()
        status_norm = "Mastered" if status.lower() in ("mastered", "fixed", "done") else "Active"
        card_id = stable_id(prompt, correct_ja)
        audio_text = clean_audio_text(correct_ja)
        audio_url = LEGACY_AUDIO_MAP.get(card_id) or ensure_audio_clip(correct_ja, manifest, generate_audio=generate_audio)

        records.append({
            "id": card_id,
            "date": date_str,
            "prompt": prompt,
            "whatIWrote": wrong,
            "ja": correct_ja,
            "romaji": romaji,
            "tip": tip,
            "status": status_norm,
            "audioText": audio_text,
            "audioUrl": audio_url,
        })

    save_audio_manifest(manifest)
    return records


def write_outputs(records: list) -> None:
    payload = {
        "spreadsheetId": SPREADSHEET_ID,
        "spreadsheetUrl": SPREADSHEET_URL,
        "updatedAt": datetime.datetime.now().isoformat(timespec="seconds"),
        "mistakes": records,
    }
    with open(MISTAKES_JSON, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    active = [r for r in records if r["status"] == "Active"]
    mastered = [r for r in records if r["status"] != "Active"]

    lines = [
        "# Personal Mistake Bank",
        "",
        f"Synced from Google Sheet: [TabiJP Mistake Log]({SPREADSHEET_URL})",
        "",
        f"- **Active mistakes:** {len(active)}",
        f"- **Mastered:** {len(mastered)}",
        "",
        "---",
        "",
        "## Active Mistakes",
        "",
    ]

    if not active:
        lines.append("_No active mistakes right now — nice work!_")
        lines.append("")
    else:
        lines.append("| Date | English Prompt | What I Wrote | Correct Japanese | Romaji | Tip |")
        lines.append("| --- | --- | --- | --- | --- | --- |")
        for r in active:
            def esc(s):
                return (s or "—").replace("|", "\\|").replace("\n", " ")
            lines.append(
                f"| {esc(r['date'])} | {esc(r['prompt'])} | {esc(r['whatIWrote'])} | **{esc(r['ja'])}** | {esc(r['romaji'])} | {esc(r['tip'])} |"
            )
        lines.append("")

    if mastered:
        lines.extend([
            "## Mastered",
            "",
            "| Date | English Prompt | What I Wrote | Correct Japanese |",
            "| --- | --- | --- | --- |",
        ])
        for r in mastered:
            def esc(s):
                return (s or "—").replace("|", "\\|").replace("\n", " ")
            lines.append(f"| {esc(r['date'])} | {esc(r['prompt'])} | {esc(r['whatIWrote'])} | {esc(r['ja'])} |")
        lines.append("")

    with open(MISTAKES_MD, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    print(f"[ok] Saved {len(records)} mistakes ({len(active)} Active, {len(mastered)} Mastered) -> mistakes.json & mistakes.md")


def read_google_sheet_rows() -> list:
    if not shutil.which("gsheets"):
        raise RuntimeError(
            "gsheets CLI is not on PATH. Run sync inside Antigravity, or download CSV from Google Sheets and run:\n"
            "  python3 mistakes_tool.py import-csv your_mistakes.csv"
        )
    cmd = ["gsheets", "readonly", "read", SPREADSHEET_ID, f"{SHEET_TAB}!A1:G500", "--json"]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"gsheets read failed:\n{res.stderr or res.stdout}")
    return json.loads(res.stdout)


def append_google_sheet_row(row: list) -> bool:
    if not shutil.which("gsheets"):
        return False
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as f:
        json.dump([{"op": "append", "range": f"{SHEET_TAB}!A1", "data": [row]}], f, ensure_ascii=False)
        batch_path = f.name
    try:
        res = subprocess.run(
            ["gsheets", "mutate", "batch", SPREADSHEET_ID, "-f", batch_path],
            capture_output=True,
            text=True,
        )
        if res.returncode != 0:
            print(f"[warn] Could not append to Google Sheet: {res.stderr or res.stdout}", file=sys.stderr)
            return False
        print("[ok] Appended new mistake to Google Sheet: TabiJP Mistake Log")
        return True
    finally:
        if os.path.exists(batch_path):
            os.remove(batch_path)


def git_push(message: str) -> None:
    subprocess.run(["git", "-C", BASE_DIR, "add", "mistakes.json", "mistakes.md", "audio"], check=True)
    diff = subprocess.run(["git", "-C", BASE_DIR, "diff", "--cached", "--quiet"])
    if diff.returncode == 0:
        print("[git] No changes to push.")
        return
    subprocess.run(["git", "-C", BASE_DIR, "commit", "-m", message], check=True)
    subprocess.run(["git", "-C", BASE_DIR, "push", "origin", "main"], check=True)
    print("[git] Pushed live to GitHub Pages (updates on iPhone in ~30s)!")


def cmd_sync(args) -> None:
    rows = read_google_sheet_rows()
    records = rows_to_records(rows, generate_audio=not args.no_audio)
    write_outputs(records)
    if args.push:
        git_push(f"Sync {len(records)} mistakes from Google Sheet")


def cmd_import_csv(args) -> None:
    with open(args.csv_path, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    records = rows_to_records(rows, generate_audio=not args.no_audio)
    write_outputs(records)
    if args.push:
        git_push(f"Import {len(records)} mistakes from CSV")


def cmd_add(args) -> None:
    date_str = datetime.date.today().isoformat()
    prompt = args.prompt or input("English prompt (what you wanted to say): ").strip()
    wrong = args.wrong if args.wrong is not None else input("What I wrote (my mistake): ").strip()
    correct = args.correct or input("Correct Japanese: ").strip()
    romaji = args.romaji if args.romaji is not None else input("Romaji (optional, press Enter to skip): ").strip()
    tip = args.tip if args.tip is not None else input("Why / Tip (optional, press Enter to skip): ").strip()

    if not prompt or not correct:
        print("Error: English prompt and Correct Japanese are required.", file=sys.stderr)
        sys.exit(1)

    row = [date_str, prompt, wrong, correct, romaji, tip, "Active"]
    appended = append_google_sheet_row(row)

    if appended:
        rows = read_google_sheet_rows()
        records = rows_to_records(rows, generate_audio=not args.no_audio)
    else:
        existing = []
        if os.path.exists(MISTAKES_JSON):
            with open(MISTAKES_JSON, encoding="utf-8") as f:
                existing = json.load(f).get("mistakes", [])
        manifest = load_audio_manifest()
        audio_url = ensure_audio_clip(correct, manifest, generate_audio=not args.no_audio)
        save_audio_manifest(manifest)
        existing.append({
            "id": stable_id(prompt, correct),
            "date": date_str,
            "prompt": prompt,
            "whatIWrote": wrong,
            "ja": correct,
            "romaji": romaji,
            "tip": tip,
            "status": "Active",
            "audioText": clean_audio_text(correct),
            "audioUrl": audio_url,
        })
        records = existing
        print("[note] Saved locally (Google Sheet update skipped because gsheets CLI was not found).")

    write_outputs(records)
    if args.push:
        git_push(f"Add mistake: {prompt[:40]}")


def cmd_list(_args) -> None:
    if not os.path.exists(MISTAKES_JSON):
        print("No mistakes.json yet. Run: python3 mistakes_tool.py sync")
        return
    with open(MISTAKES_JSON, encoding="utf-8") as f:
        data = json.load(f)
    mistakes = data.get("mistakes", [])
    print(f"TabiJP Mistake Log ({len(mistakes)} total) — {SPREADSHEET_URL}\n")
    for i, m in enumerate(mistakes, 1):
        badge = "🎯" if m.get("status") == "Active" else "✅"
        print(f"{i}. {badge} [{m.get('date')}] {m.get('prompt')}")
        if m.get("whatIWrote"):
            print(f"     ✗ Wrote:   {m['whatIWrote']}")
        print(f"     ✓ Correct: {m.get('ja')}  ({m.get('romaji') or ''})")
        if m.get("tip"):
            print(f"     💡 Tip:    {m['tip']}")
        print()


def main() -> None:
    parser = argparse.ArgumentParser(description="TabiJP Mistake Recorder & Google Sheets Sync")
    sub = parser.add_subparsers(dest="command", required=True)

    p_sync = sub.add_parser("sync", help="Sync mistakes from Google Sheets to TabiJP")
    p_sync.add_argument("--no-audio", action="store_true", help="Skip generating new Kyoko audio clips")
    p_sync.add_argument("--push", action="store_true", help="Commit & push changes to GitHub Pages")
    p_sync.set_defaults(func=cmd_sync)

    p_add = sub.add_parser("add", help="Record a new mistake (interactive or via flags)")
    p_add.add_argument("--prompt", help="English prompt")
    p_add.add_argument("--wrong", help="What you wrote")
    p_add.add_argument("--correct", help="Correct Japanese")
    p_add.add_argument("--romaji", help="Romaji reading")
    p_add.add_argument("--tip", help="Why / memory tip")
    p_add.add_argument("--no-audio", action="store_true", help="Skip audio generation")
    p_add.add_argument("--push", action="store_true", help="Commit & push changes to GitHub Pages")
    p_add.set_defaults(func=cmd_add)

    p_csv = sub.add_parser("import-csv", help="Sync mistakes from a CSV exported from Google Sheets")
    p_csv.add_argument("csv_path", help="Path to CSV file")
    p_csv.add_argument("--no-audio", action="store_true", help="Skip audio generation")
    p_csv.add_argument("--push", action="store_true", help="Commit & push changes to GitHub Pages")
    p_csv.set_defaults(func=cmd_import_csv)

    p_list = sub.add_parser("list", help="List recorded mistakes")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
