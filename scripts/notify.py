#!/usr/bin/env python3
"""Render Warm Editorial Book-Excerpt HTML card and notify via PushPlus (WeChat) and/or QQ Mail SMTP."""
from __future__ import annotations

import base64
from email.message import EmailMessage
import html
import json
import mimetypes
import os
import smtplib
import ssl
import sys
import time
import urllib.error
import urllib.request

PUSHPLUS_URL = "https://www.pushplus.plus/send"
QQ_SMTP_HOST = "smtp.qq.com"


def esc(text: str) -> str:
    return html.escape(str(text or "")).replace("\n", "<br>")


def warm_cdn_url(url: str) -> None:
    """Trigger CDN edge cache warm-up so WeChat loads the GitHub-hosted wallpaper promptly."""
    if not url:
        return
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "DailyLiteraryBot/1.0"})
            with urllib.request.urlopen(req, timeout=10) as resp:
                if resp.status == 200:
                    print(f"INFO: CDN image ready ({resp.status}): {url}")
                    return
        except Exception as e:
            print(f"INFO: CDN warm-up attempt {attempt + 1} pending ({e})")
            time.sleep(2)


def render_warm_book_card(card: dict, image_url: str = "", raw_image_url: str = "") -> str:
    date_str = esc(card.get("date", ""))
    weekday = esc(card.get("weekday", ""))
    category = esc(card.get("category", "每日文学共读"))
    work_title = esc(card.get("work_title", ""))
    author = esc(card.get("author", ""))

    img_block = ""
    if image_url:
        backup_html = ""
        if raw_image_url and raw_image_url != image_url:
            backup_html = f" · <a href='{esc(raw_image_url)}' style='color:#A8583B;text-decoration:none;'>原图备用链接</a>"
        img_block = f"""
        <div style="margin:18px 0 22px 0;">
          <img src="{esc(image_url)}" alt="今日金句手机壁纸" style="width:100%;height:auto;border-radius:10px;display:block;border:1px solid #EAE0D2;" />
          <div style="margin-top:8px;font-size:12px;color:#8E7F70;text-align:center;line-height:1.5;">
            长按上方图片可保存 1264×2780 高清竖屏壁纸{backup_html}
          </div>
        </div>
        """

    guide_html = ""
    for item in card.get("guide", []):
        label = esc(item.get("label", ""))
        text = esc(item.get("text", ""))
        guide_html += f"""
        <div style="margin-bottom:12px;line-height:1.78;font-size:14.5px;color:#3A342E;">
          <span style="display:inline-block;color:#A8583B;font-weight:600;margin-right:4px;">▪ {label}：</span>{text}
        </div>
        """

    quotes_html = ""
    for idx, q in enumerate(card.get("quotes", []), start=1):
        tag = esc(q.get("tag", f"金句 {idx}"))
        text = esc(q.get("text", ""))
        source = esc(q.get("source", ""))
        insight = esc(q.get("insight", ""))
        memory = esc(q.get("memory", ""))
        quotes_html += f"""
        <div style="background:#FAF5EC;border-left:3.5px solid #B56042;border-radius:0 10px 10px 0;padding:16px 16px 14px 16px;margin-bottom:16px;">
          <div style="font-size:12px;color:#A8583B;font-weight:600;letter-spacing:0.5px;margin-bottom:8px;">0{idx} · {tag}</div>
          <div style="font-family:Georgia,'Songti SC','STSong','Noto Serif CJK SC',serif;font-size:16.5px;line-height:1.82;color:#241F1B;font-weight:500;">“{text}”</div>
          <div style="margin-top:8px;font-size:12.5px;color:#7D6E5F;text-align:right;">—— {source}</div>
          <div style="margin-top:12px;padding-top:10px;border-top:1px dashed #E4D7C5;font-size:13.5px;line-height:1.72;color:#4E453D;">
            <div style="margin-bottom:6px;"><strong style="color:#8C4A32;">妙处：</strong>{insight}</div>
            <div><strong style="color:#8C4A32;">助记：</strong>{memory}</div>
          </div>
        </div>
        """

    reading_tip = esc(card.get("reading_tip", ""))
    tip_block = ""
    if reading_tip:
        tip_block = f"""
        <div style="margin-top:20px;padding:13px 15px;background:#F5EFE4;border-radius:8px;font-size:13.5px;line-height:1.7;color:#5E5348;">
          <span style="color:#A8583B;font-weight:600;">🔖 翻书小引：</span>{reading_tip}
        </div>
        """

    return f"""
    <div style="background:#F3ECE0;padding:14px 10px;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Hiragino Sans GB',sans-serif;">
      <div style="max-width:660px;margin:0 auto;background:#FFFDF9;border:1px solid #E7DCCB;border-radius:14px;padding:22px 20px;box-shadow:0 4px 18px rgba(92,68,45,0.06);">
        <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:1px solid #EFE6D8;padding-bottom:12px;margin-bottom:16px;">
          <span style="font-size:12px;color:#A8583B;background:#FBF0EA;padding:3px 10px;border-radius:99px;font-weight:600;letter-spacing:0.4px;">{category}</span>
          <span style="font-size:12px;color:#8E7F70;">{date_str} · {weekday}</span>
        </div>

        <div style="margin-bottom:6px;font-family:Georgia,'Songti SC','STSong','Noto Serif CJK SC',serif;font-size:21px;font-weight:700;color:#241F1B;line-height:1.4;">{work_title}</div>
        <div style="font-size:13.5px;color:#7D6E5F;margin-bottom:14px;">{author}</div>

        {img_block}

        <div style="font-size:13px;color:#9A8A7A;letter-spacing:1.5px;font-weight:600;margin:18px 0 10px 0;">一、今日微导读</div>
        {guide_html}

        <div style="font-size:13px;color:#9A8A7A;letter-spacing:1.5px;font-weight:600;margin:22px 0 12px 0;">二、金句背诵卡</div>
        {quotes_html}

        {tip_block}
      </div>
    </div>
    """.strip()


def render_plain_markdown(card: dict, prefix: str = "", image_url: str = "") -> str:
    lines: list[str] = []
    if prefix:
        lines.extend([prefix.strip(), "", "---", ""])
    lines.append(f"# 📖 每日文学共读与金句背诵卡（{card.get('date', '')} · {card.get('weekday', '')} · {card.get('category', '')}）")
    lines.append(f"**{card.get('work_title', '')}** · {card.get('author', '')}")
    if image_url:
        lines.append(f"\n今日高清竖屏壁纸（1264×2780）：{image_url}")
    lines.append("\n## 一、今日微导读")
    for item in card.get("guide", []):
        lines.append(f"- **{item.get('label', '')}**：{item.get('text', '')}")
    lines.append("\n## 二、金句背诵卡")
    for idx, q in enumerate(card.get("quotes", []), start=1):
        lines.append(f"\n### {idx}. {q.get('tag', '')}")
        lines.append(f"> “{q.get('text', '')}”\n> —— {q.get('source', '')}")
        lines.append(f"- **妙处**：{q.get('insight', '')}")
        lines.append(f"- **助记**：{q.get('memory', '')}")
    if card.get("reading_tip"):
        lines.append(f"\n## 三、翻书小引\n{card['reading_tip']}")
    return "\n".join(lines)


def send_pushplus(title: str, html_body: str, token: str) -> None:
    payload = {
        "token": token.strip(),
        "title": title,
        "content": html_body,
        "template": "html",
    }
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        PUSHPLUS_URL,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        result = json.loads(resp.read().decode("utf-8", errors="replace"))
        if result.get("code") == 200:
            print(f"SUCCESS: PushPlus sent WeChat card (msg={result.get('msg')})")
        else:
            raise RuntimeError(f"PushPlus failed: code={result.get('code')}, msg={result.get('msg')}")


def send_qq_mail(
    sender: str,
    auth_code: str,
    to_addr: str,
    subject: str,
    plain_body: str,
    attachment_path: str | None = None,
) -> None:
    auth_code = "".join(auth_code.split())
    msg = EmailMessage()
    msg["From"] = sender.strip()
    msg["To"] = to_addr.strip()
    msg["Subject"] = subject
    msg.set_content(plain_body)

    if attachment_path and os.path.exists(attachment_path):
        ctype, encoding = mimetypes.guess_type(attachment_path)
        if ctype is None or encoding is not None:
            ctype = "application/octet-stream"
        maintype, subtype = ctype.split("/", 1)
        with open(attachment_path, "rb") as af:
            msg.add_attachment(
                af.read(),
                maintype=maintype,
                subtype=subtype,
                filename=os.path.basename(attachment_path),
            )

    context = ssl.create_default_context()
    server = None
    try:
        server = smtplib.SMTP_SSL(QQ_SMTP_HOST, 465, local_hostname="localhost", context=context, timeout=20)
        code, resp = server.docmd("AUTH", "LOGIN")
        if code != 334:
            raise RuntimeError(f"AUTH LOGIN rejected: {code} {resp!r}")
        code, resp = server.docmd(base64.b64encode(sender.strip().encode("utf-8")).decode("ascii"))
        if code != 334:
            raise RuntimeError(f"Username rejected: {code} {resp!r}")
        code, resp = server.docmd(base64.b64encode(auth_code.encode("utf-8")).decode("ascii"))
        if code != 235:
            raise RuntimeError(f"Auth rejected: {code} {resp.decode('utf-8', errors='replace')}")
        server.send_message(msg)
        print(f"SUCCESS: QQ Mail sent to {to_addr}")
    finally:
        if server is not None:
            try:
                server.quit()
            except Exception:
                pass
