#!/usr/bin/env python3
"""Generate verified daily literary guide + memorizable quotes via Gemini API with Google Search."""
from __future__ import annotations

from datetime import datetime
import json
import os
from typing import List
from zoneinfo import ZoneInfo

from google import genai
from google.genai import types
from pydantic import BaseModel, Field

TZ_SHANGHAI = ZoneInfo("Asia/Shanghai")

WEEKDAY_NAMES = ["星期一", "星期二", "星期三", "星期四", "星期五", "星期六", "星期日"]

WEEKDAY_THEMES = {
    0: ("中国现当代经典小说与散文", "如史铁生、汪曾祺、余华、鲁迅、沈从文、迟子建、萧红、王小波、张爱玲、老舍、钱钟书等"),
    1: ("世界文学经典名作", "如加缪、马尔克斯、毛姆、黑塞、契诃夫、托尔斯泰、卡夫卡、石黑一雄、博尔赫斯、川端康成、茨威格等"),
    2: ("中国古典文学与诗词古文", "如苏轼、辛弃疾、杜甫、王维、李白、归有光、张岱、柳宗元、欧阳修、《古文观止》《世说新语》等"),
    3: ("近年热门高口碑新作与文学奖佳作", "茅盾文学奖、鲁迅文学奖、诺贝尔文学奖、布克奖、豆瓣近年高分文学佳作（请务必联网核实真实获奖与口碑信息）"),
    4: ("历史随笔、人物传记与思想文化佳作", "如黄仁宇、钱穆、许倬云、茨威格《人类群星闪耀时》、葛兆光、李泽厚及优秀历史人物传记等"),
    5: ("中外经典短篇小说与叙事名篇", "篇幅精悍、结构精巧、适合周末一口气读完的短篇佳作"),
    6: ("温润散文随笔与生活哲思小品", "文字舒缓治愈、有生活质感与人生洞察，适合周日清晨静心品读"),
}


class GuideItem(BaseModel):
    label: str = Field(description="小标题，如：核心处境、文学质感、最动人的名场面")
    text: str = Field(description="精炼、有洞见的导读文字，60–110字")


class QuoteItem(BaseModel):
    tag: str = Field(description="标签，如：意境与审美之句、哲思与表达之句")
    text: str = Field(description="经联网核实的原著精确原文（不含外层引号）")
    source: str = Field(description="准确出处：作者、书名/篇目，外文作品注明公认经典译者")
    insight: str = Field(description="1–2句话点拨其语言张力或思想深度")
    memory: str = Field(description="拆解句式节奏或核心意象帮助快速背诵，并说明适用心境或表达场景")


class LiteraryCard(BaseModel):
    work_title: str = Field(description="作品名，带书名号，如《陶庵梦忆》")
    author: str = Field(description="作者与时代/国别，外文作品可附推荐译本，如：明·张岱")
    guide: List[GuideItem] = Field(description="严格 3 条微导读：核心处境、文学质感、最动人的名场面")
    quotes: List[QuoteItem] = Field(description="严格 2 句经核实的原著真金句：第1句偏意境审美，第2句兼顾哲思与日常表达引用")
    reading_tip: str = Field(description="一句话翻书小引：适合何时翻开全书或优先从哪篇读起")
    wallpaper_quote: str = Field(description="适合印在竖屏手机壁纸上的金句原文（优先选用第1句或其中最凝练的25–55字原句，必须一字不差）")
    wallpaper_source: str = Field(description="壁纸金句的简明署名出处，如：明·张岱《陶庵梦忆·湖心亭看雪》")
    wallpaper_art_prompt: str = Field(
        description=(
            "A detailed English art prompt for a 9:16 vertical mobile phone lock-screen wallpaper inspired by wallpaper_quote. "
            "Must specify: upper 52% clean serene uncluttered negative space for phone clock and poetry typography, "
            "lower 48% atmospheric refined editorial/ink-wash/oil/watercolor illustration matching the book's cultural style and season, "
            "warm xuan-paper or museum-grade muted palette, strictly NO text, NO characters, NO letters, NO seals, NO watermarks, NO borders."
        )
    )


def load_history(history_path: str) -> list[dict]:
    if not os.path.exists(history_path):
        return []
    with open(history_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return data if isinstance(data, list) else []


def save_history(history_path: str, history: list[dict]) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(history_path)), exist_ok=True)
    with open(history_path, "w", encoding="utf-8") as f:
        json.dump(history[-180:], f, ensure_ascii=False, indent=2)


def generate_daily_card(history_path: str, target_date: datetime | None = None) -> dict:
    now = target_date or datetime.now(TZ_SHANGHAI)
    weekday_idx = now.weekday()
    weekday_cn = WEEKDAY_NAMES[weekday_idx]
    category, examples = WEEKDAY_THEMES[weekday_idx]
    date_iso = now.strftime("%Y-%m-%d")
    date_dot = now.strftime("%Y.%m.%d")

    history = load_history(history_path)
    recent_works = [item.get("work_title", "") for item in history[-90:] if item.get("work_title")]
    avoid_clause = "、".join(recent_works) if recent_works else "暂无"

    prompt = f"""今天是 {now.strftime('%Y年%m月%d日')}（{weekday_cn}），请你为一位热爱文学、希望拓宽阅读视野并每天背诵 1–2 句经典金句的读者，策划今天的《每日文学共读与金句背诵卡》（3–5 分钟读完）。

【今日轮换板块】
- 板块：{category}
- 参考方向：{examples}

【选书与防重硬性要求】
1. 严禁重复以下近期已推荐作品：{avoid_clause}
2. 结合今日公历日期（{now.month}月{now.day}日）与当季物候，或文学史上的相关纪念，主动拓宽视野，不要总是挑选最泛滥的几本中学课本常见书。
3. 必须使用 Google Search 联网核实：
   - 作品的准确书名、作者、（外文）公认经典译者；
   - 两句入选金句的**逐字原著原文**与准确出处；
   - **防伪铁律**：严禁收录网上张冠李戴的“伪名言”（如伪托杨绛、鲁迅、张爱玲、马尔克斯、莫言等的鸡汤句）；凡无法核实原著出处的句子一律剔除。

【内容风格要求】
- 微导读拒绝百度百科式生平流水账，讲出真正打动成年读者的文学质感与人生共鸣；
- 2 句金句审美与实用兼顾：第 1 句侧重文学意境与审美张力，第 2 句凝练有力、既富哲思又适合在日常交流或写作中引用；
- `wallpaper_quote` 从 2 句金句中选取最具画面感、长度在 20–58 字之间的原句，保证一字不差；
- `wallpaper_art_prompt` 用英文描述一幅契合该金句意境的 9:16 竖屏艺术插画，风格随作品文化气质自然切换（如中国古典可用宋明水墨宣纸，外国经典可用淡雅油画/版画/胶片质感，现当代可用温暖水彩/纸本插画），务必强调上半部 52% 保持干净留白以适配手机锁屏时钟与金句排版，绝对不包含任何文字、印章、水印或边框。
"""

    model_name = os.environ.get("GEMINI_TEXT_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    client = genai.Client()

    response = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=types.GenerateContentConfig(
            tools=[types.Tool(google_search=types.GoogleSearch())],
            response_mime_type="application/json",
            response_schema=LiteraryCard,
            temperature=0.65,
        ),
    )

    if not response.text:
        raise RuntimeError("Gemini text model returned empty response.")

    parsed = LiteraryCard.model_validate_json(response.text)
    card = parsed.model_dump()
    card["date_iso"] = date_iso
    card["date"] = date_dot
    card["weekday"] = weekday_cn
    card["category"] = category
    card["text_model"] = model_name
    return card


if __name__ == "__main__":
    result = generate_daily_card("data/history.json")
    print(json.dumps(result, ensure_ascii=False, indent=2))
