#!/usr/bin/env python3
"""Generate artwork via Gemini/Imagen API and compose an exact 1264x2780 portrait wallpaper."""
from __future__ import annotations

from io import BytesIO
import os
import re
import sys

from google import genai
from google.genai import types
from PIL import Image, ImageDraw, ImageFont, ImageStat

FONT_CANDIDATES = [
    # Ubuntu / GitHub Actions (fonts-noto-cjk)
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSerifCJK-Medium.ttc",
    "/usr/share/fonts/truetype/noto/NotoSerifCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    # macOS local testing
    "/System/Library/Fonts/Supplemental/Songti.ttc",
    "/System/Library/Fonts/STHeiti Medium.ttc",
]


def load_serif_font(size: int) -> ImageFont.FreeTypeFont:
    for path in FONT_CANDIDATES:
        if os.path.exists(path):
            # For NotoSerifCJK.ttc, index 2 is Simplified Chinese (SC) on Debian/Ubuntu; fallback to 0
            preferred_indices = (2, 0) if "NotoSerifCJK" in path or "NotoSansCJK" in path else (0,)
            for idx in preferred_indices:
                try:
                    return ImageFont.truetype(path, size=size, index=idx)
                except Exception:
                    continue
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    print("WARN: No CJK serif font found; falling back to PIL default font.", file=sys.stderr)
    return ImageFont.load_default()


def generate_raw_artwork(art_prompt: str) -> Image.Image:
    """Generate a 9:16 artwork using Imagen 4 or Gemini native image model with graceful fallback."""
    client = genai.Client()
    configured = os.environ.get("GEMINI_IMAGE_MODEL", "").strip() or "imagen-4.0-generate-001"
    candidates = [configured]
    for fallback in ("imagen-4.0-generate-001", "gemini-2.5-flash-image"):
        if fallback not in candidates:
            candidates.append(fallback)

    errors: list[str] = []
    for model_name in candidates:
        try:
            if model_name.startswith("imagen"):
                resp = client.models.generate_images(
                    model=model_name,
                    prompt=art_prompt,
                    config=types.GenerateImagesConfig(
                        number_of_images=1,
                        aspect_ratio="9:16",
                    ),
                )
                if resp.generated_images:
                    img_bytes = resp.generated_images[0].image.image_bytes
                    print(f"INFO: Generated artwork via {model_name}")
                    return Image.open(BytesIO(img_bytes))
                raise RuntimeError("No images returned by generate_images.")
            else:
                config_kwargs = {"response_modalities": ["IMAGE"]}
                if hasattr(types, "ImageConfig"):
                    config_kwargs["image_config"] = types.ImageConfig(aspect_ratio="9:16")
                resp = client.models.generate_content(
                    model=model_name,
                    contents=art_prompt,
                    config=types.GenerateContentConfig(**config_kwargs),
                )
                for cand in resp.candidates or []:
                    for part in cand.content.parts or []:
                        if getattr(part, "inline_data", None) and part.inline_data.data:
                            print(f"INFO: Generated artwork via {model_name}")
                            return Image.open(BytesIO(part.inline_data.data))
                raise RuntimeError("No inline image data returned by generate_content.")
        except Exception as e:
            errors.append(f"{model_name}: {type(e).__name__}: {e}")
            print(f"WARN: Image generation attempt failed ({model_name}): {e}", file=sys.stderr)

    raise RuntimeError("All image generation models failed: " + " | ".join(errors))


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
    raw_img: Image.Image,
    out_path: str,
    quote: str,
    source: str,
    width: int = 1264,
    height: int = 2780,
) -> str:
    """Compose a 1264x2780 lock-screen-safe portrait literary quote wallpaper."""
    canvas = crop_and_resize(raw_img.convert("RGBA"), width, height)

    # Sample brightness in quote zone (~28% to 56% vertically)
    text_zone = canvas.crop(
        (int(width * 0.10), int(height * 0.28), int(width * 0.90), int(height * 0.56))
    ).convert("L")
    avg_luma = ImageStat.Stat(text_zone).mean[0]
    is_light_bg = avg_luma >= 135

    # Soft atmospheric scrim behind text for crisp legibility
    overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    odraw = ImageDraw.Draw(overlay)
    tint_rgb = (248, 244, 236) if is_light_bg else (22, 20, 18)
    band_top = int(height * 0.22)
    band_mid = int(height * 0.40)
    band_bot = int(height * 0.62)
    max_alpha = 115 if is_light_bg else 145
    for y in range(band_top, band_bot):
        if y <= band_mid:
            ratio = (y - band_top) / max(1, band_mid - band_top)
        else:
            ratio = 1.0 - (y - band_mid) / max(1, band_bot - band_mid)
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
    if out_path.lower().endswith((".jpg", ".jpeg")):
        final_rgb.save(out_path, format="JPEG", quality=90, optimize=True)
    else:
        final_rgb.save(out_path, format="PNG", optimize=True)

    size_kb = os.path.getsize(out_path) / 1024
    print(f"SUCCESS: Saved {width}x{height} wallpaper ({size_kb:.1f} KB) to {out_path}")
    return out_path
