#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Персональные OG-карточки 1200×630 для страниц /reviews/level-1/<ключ>/ → assets/og/<ключ>.jpg.

Слева фото выпускника целиком (assets/people/<ключ>.jpg, квадрат со скруглением: кадр не режется),
справа надзаголовок, имя и строка о программе. Тексты отзыва в картинку не идут: цитата стоит
в og:description. Название программы — «Магия и наука коучинга», слов об аккредитации на карточке нет.

Запуск:  python3 build_og.py [--force] [ключ ...]
  Без --force пересобирает только карточки, которых нет или которые старше фото.
  Шрифт: Montserrat[wght].ttf из ~/Library/Fonts (другой путь — $OG_FONT), нужен с кириллицей.
  После сборки: python3 build.py --media kinescope (подхватит ?v=mtime).
"""
import json
import os
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
PEOPLE = HERE / "assets" / "people"
POSTERS = HERE / "assets" / "posters"
OUT = HERE / "assets" / "og"
SKIP = {"p2_02_ekaterina_baltabaeva"}  # как в build.py
W, H = 1200, 630
PHOTO = 470
FONT = Path(os.environ.get("OG_FONT") or Path.home() / "Library" / "Fonts" / "Montserrat[wght].ttf")


def _font(size, weight):
    """Montserrat (переменный, с кириллицей). Poppins и Zalando Sans Expanded, которыми набран сайт,
    кириллицы не содержат: на сайте русский текст рисует запасной шрифт, а PIL даёт квадраты."""
    f = ImageFont.truetype(str(FONT), size)
    f.set_variation_by_axes([weight])
    return f


def head_font(size):
    return _font(size, 700)


def text_font(size, bold=False):
    return _font(size, 600 if bold else 500)


def gradient(size, c0, c1, horizontal=False):
    w, h = size
    g = Image.linear_gradient("L").resize((w, h))
    if horizontal:
        g = Image.linear_gradient("L").rotate(90, expand=True).resize((w, h))
    return Image.composite(Image.new("RGB", size, c1), Image.new("RGB", size, c0), g)


def spaced(draw, xy, text, font, fill, spacing):
    x, y = xy
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill)
        x += draw.textlength(ch, font=font) + spacing


def card(key, name):
    S = 2  # рисуем вдвое крупнее и уменьшаем: гладкие скругления
    img = gradient((W * S, H * S), (242, 245, 252), (255, 255, 255))
    d = ImageDraw.Draw(img)
    for r, cx, cy in ((410, -40, 60), (280, -40, 60)):   # фирменные кольца, как на общей карточке
        d.ellipse([(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S], outline=(228, 231, 250), width=2 * S)

    src = PEOPLE / f"{key}.jpg"
    if src.exists():
        ph = Image.open(src).convert("RGB").resize((PHOTO * S, PHOTO * S), Image.LANCZOS)
    else:  # кадра-портрета нет: постер 16:9 вписываем целиком, поля — тёмные
        po = Image.open(POSTERS / f"{key}.jpg").convert("RGB")
        ph = Image.new("RGB", (PHOTO * S, PHOTO * S), (11, 11, 15))
        po = po.resize((PHOTO * S, round(PHOTO * S * po.height / po.width)), Image.LANCZOS)
        ph.paste(po, (0, (PHOTO * S - po.height) // 2))
    mask = Image.new("L", ph.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, ph.width - 1, ph.height - 1], radius=44 * S, fill=255)
    px, py = 72, (H - PHOTO) // 2
    img.paste(ph, (px * S, py * S), mask)

    # значок «видео» на углу фото
    br = 54
    bx, by = px + PHOTO - 22, py + PHOTO - 22
    badge = gradient((2 * br * S, 2 * br * S), (63, 100, 240), (39, 0, 154))
    bm = Image.new("L", badge.size, 0)
    ImageDraw.Draw(bm).ellipse([0, 0, badge.width - 1, badge.height - 1], fill=255)
    d.ellipse([(bx - br - 7) * S, (by - br - 7) * S, (bx + br + 7) * S, (by + br + 7) * S], fill=(255, 255, 255))
    img.paste(badge, ((bx - br) * S, (by - br) * S), bm)
    t = 20
    d.polygon([((bx - t * .7) * S, (by - t) * S), ((bx - t * .7) * S, (by + t) * S), ((bx + t * 1.05) * S, by * S)], fill=(255, 255, 255))

    x0 = px + PHOTO + 76
    maxw = W - x0 - 56
    eyebrow = text_font(19 * S, bold=True)
    spaced(d, (x0 * S, 142 * S), "ВИДЕООТЗЫВ ВЫПУСКНИКА", eyebrow, (107, 107, 112), 2.6 * S)

    words = name.split()
    size = 58
    while size > 34:
        f = head_font(size * S)
        if max(d.textlength(w_, font=f) for w_ in words) <= maxw * S:
            break
        size -= 2
    f = head_font(size * S)
    lines, cur = [], ""
    for w_ in words:
        trial = (cur + " " + w_).strip()
        if cur and d.textlength(trial, font=f) > maxw * S:
            lines.append(cur)
            cur = w_
        else:
            cur = trial
    lines.append(cur)
    y = 190
    for ln in lines:
        d.text((x0 * S, y * S), ln, font=f, fill=(29, 29, 31))
        y += round(size * 1.14)

    y += 22
    sub = text_font(25 * S)
    for ln in ("о программе", "«Магия и наука коучинга»"):
        d.text((x0 * S, y * S), ln, font=sub, fill=(76, 76, 84))
        y += 36

    brand = text_font(17 * S, bold=True)
    spaced(d, (x0 * S, (H - 92) * S), "IAKUBAN COACHING ACADEMY", brand, (61, 61, 240), 3.2 * S)
    return img.resize((W, H), Image.LANCZOS)


def main():
    OUT.mkdir(exist_ok=True)
    force = "--force" in sys.argv
    only = {a for a in sys.argv[1:] if a.startswith("p") and "_" in a}
    made = kept = 0
    for f in sorted(DATA.glob("quotes_p*.json")):
        c = json.loads(f.read_text(encoding="utf-8"))
        for it in c["items"]:
            key = f'p{c["cohort"]}_{it["file"][:-4]}'
            if key in SKIP or (only and key not in only):
                continue
            out = OUT / f"{key}.jpg"
            src = PEOPLE / f"{key}.jpg"
            if out.exists() and not force and not (src.exists() and src.stat().st_mtime > out.stat().st_mtime):
                kept += 1
                continue
            card(key, it["name"]).save(out, "JPEG", quality=88, optimize=True, progressive=True)
            made += 1
    print(f"og: собрано {made}, без изменений {kept}, папка {OUT}")


if __name__ == "__main__":
    main()
