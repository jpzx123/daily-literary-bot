#!/usr/bin/env python3
"""Main orchestrator for Daily Literary Reading & Portrait Wallpaper GitHub Actions workflow."""
from __future__ import annotations

import argparse
from datetime import datetime, timedelta
import json
import os
import re
import sys
from zoneinfo import ZoneInfo

from generate_content import generate_daily_card, load_history, save_history
from make_wallpaper import compose_portrait_wallpaper, generate_raw_artwork
from notify import render_plain_markdown, render_warm_book_card, send_pushplus, send_qq_mail, warm_cdn_url

TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HISTORY_PATH = os.path.join(REPO_ROOT, "data", "history.json")
WALLPAPERS_DIR = os.path.join(REPO_ROOT, "wallpapers")
CARD_OUTPUT_PATH = os.path.join(REPO_ROOT, "out", "today_card.json")


def prune_old_wallpapers(keep_days: int, today: datetime) -> list[str]:
    """Delete wallpapers older than keep_days (0 = keep forever)."""
    if keep_days <= 0 or not os.path.isdir(WALLPAPERS_DIR):
        return []
    cutoff = (today - timedelta(days=keep_days)).date()
    removed: list[str] = []
    date_pattern = re.compile(r"^(\d{4}-\d{2}-\d{2})\.(jpg|jpeg|png)$", re.IGNORECASE)
    for fname in sorted(os.listdir(WALLPAPERS_DIR)):
        m = date_pattern.match(fname)
        if not m:
            continue
        try:
            fdate = datetime.strptime(m.group(1), "%Y-%m-%d").date()
        except ValueError:
            continue
        if fdate < cutoff:
            fpath = os.path.join(WALLPAPERS_DIR, fname)
            os.remove(fpath)
            removed.append(fname)
            print(f"INFO: Pruned old wallpaper: {fname}")
    return removed


def build_image_urls(rel_wallpaper_path: str) -> tuple[str, str]:
    """Build China-friendly CDN URL (jsDelivr) + GitHub raw backup URL."""
    if not rel_wallpaper_path:
        return "", ""
    rel_clean = rel_wallpaper_path.lstrip("/")
    custom_base = os.environ.get("IMAGE_CDN_BASE", "").strip().rstrip("/")
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip()
    branch = os.environ.get("GITHUB_REF_NAME", "main").strip() or "main"

    raw_url = f"https://raw.githubusercontent.com/{repo}/{branch}/{rel_clean}" if repo else ""
    if custom_base:
        return f"{custom_base}/{rel_clean}", raw_url
    if repo:
        # jsDelivr caches GitHub public repo files with fast Asia/China edge delivery
        cdn_url = f"https://cdn.jsdelivr.net/gh/{repo}@{branch}/{rel_clean}"
        return cdn_url, raw_url
    return "", ""


def phase_generate() -> None:
    now = datetime.now(TZ_SHANGHAI)
    date_iso = now.strftime("%Y-%m-%d")

    print(f"INFO: Generating literary card for {date_iso}...")
    card = generate_daily_card(HISTORY_PATH, target_date=now)

    # Generate 1264x2780 portrait wallpaper (gracefully continue with text-only if image API unavailable)
    wallpaper_rel = ""
    skip_image = os.environ.get("SKIP_WALLPAPER", "").strip().lower() in ("1", "true", "yes")
    if not skip_image:
        try:
            raw_img = generate_raw_artwork(card["wallpaper_art_prompt"])
            wallpaper_filename = f"{date_iso}.jpg"
            wallpaper_abs = os.path.join(WALLPAPERS_DIR, wallpaper_filename)
            compose_portrait_wallpaper(
                raw_img=raw_img,
                out_path=wallpaper_abs,
                quote=card["wallpaper_quote"],
                source=card["wallpaper_source"],
                width=1264,
                height=2780,
            )
            wallpaper_rel = f"wallpapers/{wallpaper_filename}"
        except Exception as e:
            print(f"WARN: Wallpaper generation skipped due to error: {e}", file=sys.stderr)
            print("WARN: Continuing with Warm Editorial text card so daily delivery is not interrupted.", file=sys.stderr)

    card["wallpaper_rel"] = wallpaper_rel

    # Update deduplication history
    history = load_history(HISTORY_PATH)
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
    save_history(HISTORY_PATH, history)

    # Prune old wallpapers from GitHub image-host folder
    keep_days = int(os.environ.get("KEEP_WALLPAPER_DAYS", "30") or "30")
    prune_old_wallpapers(keep_days, now)

    os.makedirs(os.path.dirname(CARD_OUTPUT_PATH), exist_ok=True)
    with open(CARD_OUTPUT_PATH, "w", encoding="utf-8") as f:
        json.dump(card, f, ensure_ascii=False, indent=2)
    print(f"SUCCESS: Wrote card artifact to {CARD_OUTPUT_PATH}")


def phase_notify() -> None:
    if not os.path.exists(CARD_OUTPUT_PATH):
        print(f"ERROR: Card output not found at {CARD_OUTPUT_PATH}", file=sys.stderr)
        sys.exit(1)

    with open(CARD_OUTPUT_PATH, "r", encoding="utf-8") as f:
        card = json.load(f)

    wallpaper_rel = card.get("wallpaper_rel", "")
    image_url, raw_url = build_image_urls(wallpaper_rel)
    if image_url:
        warm_cdn_url(image_url)

    title = f"每日文学共读 · {card.get('work_title', '')}"

    # 1. PushPlus WeChat Warm Editorial Book Card (with embedded GitHub-hosted wallpaper!)
    pushplus_token = os.environ.get("PUSHPLUS_TOKEN", "").strip()
    if pushplus_token:
        html_body = render_warm_book_card(card, image_url=image_url, raw_image_url=raw_url)
        send_pushplus(title=title, html_body=html_body, token=pushplus_token)
    else:
        print("INFO: PUSHPLUS_TOKEN not set; skipping WeChat PushPlus notification.")

    # 2. Optional QQ Mail SMTP (can send to self or Muse with wallpaper attached)
    qq_email = os.environ.get("QQ_EMAIL", "").strip()
    qq_auth = os.environ.get("QQ_AUTH_CODE", "").strip()
    mail_to = os.environ.get("MAIL_TO", "").strip()
    if qq_email and qq_auth and mail_to:
        prefix = os.environ.get("MAIL_PREFIX", "").strip()
        plain_body = render_plain_markdown(card, prefix=prefix, image_url=image_url)
        attach_abs = os.path.join(REPO_ROOT, wallpaper_rel) if wallpaper_rel else None
        subject = f"每日文学共读与金句背诵卡（{card.get('date_iso', '')} · {card.get('work_title', '')}）"
        send_qq_mail(
            sender=qq_email,
            auth_code=qq_auth,
            to_addr=mail_to,
            subject=subject,
            plain_body=plain_body,
            attachment_path=attach_abs,
        )
    else:
        print("INFO: QQ Mail secrets not fully configured; skipping email notification.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Daily Literary Reading & Wallpaper Bot")
    parser.add_argument("--phase", choices=["generate", "notify", "all"], default="all")
    args = parser.parse_args()

    if args.phase in ("generate", "all"):
        phase_generate()
    if args.phase in ("notify", "all"):
        phase_notify()


if __name__ == "__main__":
    main()
