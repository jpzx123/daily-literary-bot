#!/usr/bin/env python3
"""Local publisher for Antigravity automation:
1. Compose 1264x2780 portrait wallpaper with macOS Songti font
2. Update reading history & prune old wallpapers from GitHub repo
3. git commit & push to GitHub public repo (free image host)
4. Warm up jsDelivr CDN URL & send Warm Editorial Book Card HTML to WeChat via PushPlus
"""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import os
import re
import subprocess
import sys
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw, ImageFont, ImageStat

# Reuse Warm Editorial Book Card HTML renderer & PushPlus sender from notify.py
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

from notify import render_warm_book_card, send_pushplus, warm_cdn_url

TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")
REPO_ROOT = os.path.dirname(SCRIPT_DIR)
HISTORY_PATH = os.path.join(REPO_ROOT, "data", "history.json")
WALLPAPERS_DIR = os.path.join(REPO_ROOT, "wallpapers")
PUSHPLUS_TOKEN_PATH = os.path.expanduser("~/.gemini/config/secrets/pushplus_token")

GITHUB_REPO = "jpzx123/daily-literary-bot"
GITHUB_BRANCH = "main"

FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
]


def load_serif_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            try:
                return ImageFont.truetype(path, size=size, index=0)
            except Exception:
                return ImageFont.truetype(path, size=size)
    return ImageFont.load_default()


def crop_and_resize(img: Image.Image, target_w: int, target_h: int) -> Image.Image:
    src_w, src_h = img.size
    target_ratio = target_w / target_h
    src_ratio = src_w / src_h
    if src_ratio > target_ratio:
        new_w = int(src_h * target_ratio)
        left = (src_w - new_w) // 2
        img = img.crop((left, 0, left + new_w, src_h))
    else:
        new_h = int(src_w / target_ratio)
        top = (src_h - new_h) // 2
        img = img.crop((0, top, src_w, top + new_h))
    return img.resize((target_w, target_h), Image.Resampling.LANCZOS)


def wrap_chinese_text(text: str, font: ImageFont.FreeTypeFont, max_width: int) -> list[str]:
    draw = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    lines: list[str] = []
    segments = [s for s in re.split(r"(?<=[，。；！？、])", text.strip()) if s]
    current = ""
    for seg in segments:
        candidate = current + seg
        if draw.textlength(candidate, font=font) <= max_width:
            current = candidate
        else:
            if current:
                lines.append(current)
                current = ""
            if draw.textlength(seg, font=font) <= max_width:
                current = seg
            else:
                for ch in seg:
                    if draw.textlength(current + ch, font=font) <= max_width:
                        current += ch
                    else:
                        if current:
                            lines.append(current)
                        current = ch
    if current:
        lines.append(current)
    return lines


def compose_portrait_wallpaper(
    raw_path: str,
    out_path: str,
    quote: str,
    source: str,
    width: int = 1264,
    height: int = 2780,
) -> str:
    raw_img = Image.open(raw_path).convert("RGBA")
    canvas = crop_and_resize(raw_img, width, height)

    text_zone = canvas.crop(
        (int(width * 0.10), int(height * 0.28), int(width * 0.90), int(height * 0.56))
    ).convert("L")
    avg_luma = ImageStat.Stat(text_zone).mean[0]
    is_light_bg = avg_luma >= 135

    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    tint_rgb = (248, 244, 236) if is_light_bg else (22, 20, 18)
    band_top, band_mid, band_bot = int(height * 0.22), int(height * 0.40), int(height * 0.62)
    max_alpha = 115 if is_light_bg else 145
    for y in range(band_top, band_bot):
        ratio = (y - band_top) / max(1, band_mid - band_top) if y <= band_mid else 1.0 - (y - band_mid) / max(1, band_bot - band_mid)
        alpha = int(max_alpha * (ratio ** 1.4))
        odraw.line([(0, y), (width, y)], fill=(*tint_rgb, alpha))
    canvas = Image.alpha_composite(canvas, overlay)

    draw = ImageDraw.Draw(canvas)
    quote_font = load_serif_font(size=54)
    source_font = load_serif_font(size=32)

    margin_x = int(width * 0.12)
    max_text_w = int(width * 0.78)
    lines = wrap_chinese_text(quote, quote_font, max_text_w)

    line_height = 88
    start_y = int(height * 0.31)
    text_color = (42, 37, 33, 245) if is_light_bg else (250, 246, 240, 245)
    sub_color = (108, 92, 79, 235) if is_light_bg else (218, 208, 196, 230)
    accent_color = (168, 82, 56, 235)

    bar_x = margin_x - 32
    draw.rounded_rectangle(
        [bar_x, start_y + 10, bar_x + 7, start_y + len(lines) * line_height - 14],
        radius=3,
        fill=accent_color,
    )

    y = start_y
    for line in lines:
        draw.text((margin_x, y), line, font=quote_font, fill=text_color)
        y += line_height

    draw.text((margin_x, y + 26), f"—— {source}", font=source_font, fill=sub_color)

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    final_rgb = canvas.convert("RGB")
    final_rgb.save(out_path, format="JPEG", quality=90, optimize=True)
    size_kb = os.path.getsize(out_path) / 1024
    print(f"SUCCESS: Composed {width}x{height} wallpaper ({size_kb:.1f} KB) -> {out_path}")
    return out_path


def prune_old_wallpapers(keep_days: int, today: datetime) -> list[str]:
    if keep_days <= 0 or not os.path.isdir(WALLPAPERS_DIR):
        return []
    cutoff = (today - timedelta(days=keep_days)).date()
    removed: list[str] = []
    pattern = re.compile(r"^(\d{4}-\d{2}-\d{2})\.(jpg|jpeg|png)$", re.IGNORECASE)
    for fname in sorted(os.listdir(WALLPAPERS_DIR)):
        m = pattern.match(fname)
        if not m:
            continue
        try:
            fdate = datetime.strptime(m.group(1), "%Y-%m-%d").date()
        except ValueError:
            continue
        if fdate < cutoff:
            os.remove(os.path.join(WALLPAPERS_DIR, fname))
            removed.append(fname)
            print(f"INFO: Pruned expired wallpaper from GitHub host: {fname}")
    return removed


def update_history(date_iso: str, card: dict, wallpaper_rel: str) -> None:
    history: list[dict] = []
    if os.path.exists(HISTORY_PATH):
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)
            if isinstance(data, list):
                history = data
    history = [h for h in history if h.get("date") != date_iso]
    history.append(
        {
            "date": date_iso,
            "work_title": card.get("work_title", ""),
            "author": card.get("author", ""),
            "category": card.get("category", ""),
            "wallpaper": wallpaper_rel,
        }
    )
    os.makedirs(os.path.dirname(HISTORY_PATH), exist_ok=True)
    with open(HISTORY_PATH, "w", encoding="utf-8") as f:
        json.dump(history[-180:], f, ensure_ascii=False, indent=2)


def git_push_changes(date_iso: str) -> None:
    def run_git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["git", *args],
            cwd=REPO_ROOT,
            check=True,
            text=True,
            capture_output=True,
        )

    run_git("add", "wallpapers/", "data/history.json")
    diff = subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=REPO_ROOT)
    if diff.returncode == 0:
        print("INFO: No new wallpaper/history changes to commit.")
        return
    run_git("commit", "-m", f"chore: publish daily literary wallpaper ({date_iso})")
    run_git("push", "origin", GITHUB_BRANCH)
    print(f"SUCCESS: Pushed wallpaper & history to github.com/{GITHUB_REPO}")


def load_pushplus_token() -> str:
    if not os.path.exists(PUSHPLUS_TOKEN_PATH):
        raise FileNotFoundError(f"PushPlus token not found at {PUSHPLUS_TOKEN_PATH}")
    with open(PUSHPLUS_TOKEN_PATH, "r", encoding="utf-8") as f:
        token = f.read().strip()
    if not token:
        raise ValueError("PushPlus token file is empty")
    return token


def main() -> None:
    parser = argparse.ArgumentParser(description="Compose wallpaper, push to GitHub image host, and send WeChat Warm Card.")
    parser.add_argument("--card-json", required=True, help="Path to structured literary card JSON")
    parser.add_argument("--raw-image", help="Path to raw generated artwork (will be composed into 1264x2780 wallpaper)")
    parser.add_argument("--ready-wallpaper", help="Path to an already-composed 1264x2780 wallpaper image")
    parser.add_argument("--date", help="Override date YYYY-MM-DD (default: today in Asia/Shanghai)")
    parser.add_argument("--keep-days", type=int, default=30, help="Keep wallpapers for N days (0 = keep forever; default: 30)")
    parser.add_argument("--skip-push", action="store_true", help="Skip PushPlus notification (for dry tests)")
    args = parser.parse_args()

    now = datetime.now(TZ_SHANGHAI)
    date_iso = args.date or now.strftime("%Y-%m-%d")

    with open(args.card_json, "r", encoding="utf-8") as f:
        card = json.load(f)

    wallpaper_rel = ""
    out_jpg = os.path.join(WALLPAPERS_DIR, f"{date_iso}.jpg")

    if args.ready_wallpaper:
        img = Image.open(args.ready_wallpaper).convert("RGB")
        os.makedirs(WALLPAPERS_DIR, exist_ok=True)
        img.save(out_jpg, format="JPEG", quality=90, optimize=True)
        wallpaper_rel = f"wallpapers/{date_iso}.jpg"
        print(f"SUCCESS: Prepared ready wallpaper ({os.path.getsize(out_jpg)/1024:.1f} KB) -> {out_jpg}")
    elif args.raw_image:
        quote = card.get("wallpaper_quote") or (card.get("quotes", [{}])[0].get("text", ""))
        source = card.get("wallpaper_source") or (card.get("quotes", [{}])[0].get("source", ""))
        compose_portrait_wallpaper(
            raw_path=args.raw_image,
            out_path=out_jpg,
            quote=quote,
            source=source,
            width=1264,
            height=2780,
        )
        wallpaper_rel = f"wallpapers/{date_iso}.jpg"

    update_history(date_iso, card, wallpaper_rel)
    prune_old_wallpapers(args.keep_days, now)
    git_push_changes(date_iso)

    image_url = ""
    raw_url = ""
    if wallpaper_rel:
        image_url = f"https://cdn.jsdelivr.net/gh/{GITHUB_REPO}@{GITHUB_BRANCH}/{wallpaper_rel}"
        raw_url = f"https://raw.githubusercontent.com/{GITHUB_REPO}/{GITHUB_BRANCH}/{wallpaper_rel}"
        warm_cdn_url(image_url)

    if not args.skip_push:
        token = load_pushplus_token()
        title = f"每日文学共读 · {card.get('work_title', '')}"
        html_body = render_warm_book_card(card, image_url=image_url, raw_image_url=raw_url)
        send_pushplus(title=title, html_body=html_body, token=token)


if __name__ == "__main__":
    main()
