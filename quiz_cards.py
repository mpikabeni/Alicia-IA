# -*- coding: utf-8 -*-
"""
quiz_cards.py — affiches du Quiz Anime (style « affiche manga »)

  render_question_card(...)    -> bytes JPEG  (affiche de question, 1080x1080)
  render_leaderboard_card(...) -> bytes JPEG  (podium + top 10, 1080x1350)
  ensure_fonts()               -> télécharge les polices une fois (optionnel, sans erreur si hors-ligne)

Dépendance unique : Pillow. Aucun emoji n'est dessiné (les polices n'en ont pas) :
couronnes, trophées, avion Telegram… sont dessinés avec des formes.
"""
import io
import math
import os
import random
import unicodedata
import urllib.request
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps

# ------------------------------------------------------------------
# POLICES
# ------------------------------------------------------------------
FONT_DIR = Path(os.getenv("QUIZ_FONT_DIR", "") or (Path(__file__).resolve().parent / "fonts"))

_FONT_URLS = {
    "Anton-Regular.ttf": "https://github.com/google/fonts/raw/main/ofl/anton/Anton-Regular.ttf",
    "Poppins-Bold.ttf": "https://github.com/google/fonts/raw/main/ofl/poppins/Poppins-Bold.ttf",
}
_TITLE_CANDIDATES = [
    FONT_DIR / "Anton-Regular.ttf",
    "/usr/share/fonts/truetype/google-fonts/ofl/anton/Anton-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_BODY_CANDIDATES = [
    FONT_DIR / "Poppins-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    FONT_DIR / "Anton-Regular.ttf",
    "/usr/share/fonts/truetype/google-fonts/ofl/anton/Anton-Regular.ttf",
]
_font_cache = {}


def ensure_fonts():
    """Télécharge Anton + Poppins Bold dans ./fonts (une seule fois). Ne lève jamais d'erreur."""
    try:
        FONT_DIR.mkdir(parents=True, exist_ok=True)
    except Exception:
        return
    for name, url in _FONT_URLS.items():
        dest = FONT_DIR / name
        if dest.exists() and dest.stat().st_size > 10_000:
            continue
        try:
            with urllib.request.urlopen(url, timeout=15) as r:
                data = r.read()
            if len(data) > 10_000:
                dest.write_bytes(data)
        except Exception:
            pass
    _font_cache.clear()


def _font(kind, size):
    key = (kind, int(size))
    if key in _font_cache:
        return _font_cache[key]
    cands = _TITLE_CANDIDATES if kind == "title" else _BODY_CANDIDATES
    f = None
    for c in cands:
        try:
            if Path(c).exists():
                f = ImageFont.truetype(str(c), int(size))
                break
        except Exception:
            continue
    if f is None:
        try:
            f = ImageFont.load_default(size=int(size))   # Pillow >= 10.1
        except Exception:
            f = ImageFont.load_default()
    _font_cache[key] = f
    return f


# ------------------------------------------------------------------
# OUTILS
# ------------------------------------------------------------------
GOLD = (255, 196, 26)
ORANGE = (255, 122, 24)
ORANGE_D = (214, 78, 8)
WHITE = (255, 255, 255)
INK = (14, 12, 22)
PANEL = (16, 14, 30)


def clean_name(name, limit=18):
    """Garde seulement les caractères que les polices savent dessiner (pas d'emoji ni de carrés « tofu »)."""
    out = []
    for ch in str(name or ""):
        o = ord(ch)
        cat = unicodedata.category(ch)
        if o < 0x250 and cat[0] in "LNPZ" or ch in "’“”–—…" or 0x2018 <= o <= 0x201F:
            out.append(ch)
    s = " ".join("".join(out).split())
    if not s:
        s = "Joueur"
    return s if len(s) <= limit else s[: limit - 1].rstrip() + "…"


def _vgrad(size, c1, c2):
    w, h = size
    g = Image.linear_gradient("L").resize((w, h))
    return Image.composite(Image.new("RGB", (w, h), c2), Image.new("RGB", (w, h), c1), g)


def _hgrad(size, c1, c2):
    w, h = size
    g = Image.linear_gradient("L").rotate(90).resize((w, h))
    return Image.composite(Image.new("RGB", (w, h), c1), Image.new("RGB", (w, h), c2), g)


def _aa_mask(size, drawer, scale=3):
    big = Image.new("L", (size[0] * scale, size[1] * scale), 0)
    drawer(ImageDraw.Draw(big), scale)
    return big.resize(size, Image.LANCZOS)


def _rr_mask(size, radius):
    return _aa_mask(size, lambda d, s: d.rounded_rectangle(
        (0, 0, size[0] * s - 1, size[1] * s - 1), radius=radius * s, fill=255))


def _circle_mask(d):
    return _aa_mask((d, d), lambda dr, s: dr.ellipse((0, 0, d * s - 1, d * s - 1), fill=255))


def _shadow(base, box, radius=24, blur=14, offset=(0, 8), alpha=150):
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    x0, y0, x1, y1 = box
    d.rounded_rectangle((x0 + offset[0], y0 + offset[1], x1 + offset[0], y1 + offset[1]),
                        radius=radius, fill=(0, 0, 0, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    base.paste(layer, (0, 0), layer)


def _text(d, xy, s, font, fill=WHITE, stroke=0, stroke_fill=INK, anchor="mm"):
    d.text(xy, s, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_fill, anchor=anchor)


def _fit_text(d, s, kind, max_w, start, min_size=18):
    size = start
    while size > min_size:
        f = _font(kind, size)
        if d.textlength(s, font=f) <= max_w:
            return f
        size -= 2
    return _font(kind, min_size)


def _cover(im, w, h):
    return ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(0.5, 0.3))


def _contain(im, w, h):
    r = min(w / im.width, h / im.height)
    nw, nh = max(1, int(im.width * r)), max(1, int(im.height * r))
    return im.resize((nw, nh), Image.LANCZOS)


def _open(data):
    if not data:
        return None
    try:
        im = Image.open(io.BytesIO(data))
        im.load()
        return im.convert("RGB")
    except Exception:
        return None


def _to_jpeg(img, quality=90):
    buf = io.BytesIO()
    img.convert("RGB").save(buf, "JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def _halftone(base, box, color, step=16, rmax=5, direction="br"):
    d = ImageDraw.Draw(base)
    x0, y0, x1, y1 = box
    for yi, y in enumerate(range(y0, y1, step)):
        for xi, x in enumerate(range(x0, x1, step)):
            fx = (x - x0) / max(1, x1 - x0)
            fy = (y - y0) / max(1, y1 - y0)
            t = {"br": (fx + fy) / 2, "bl": ((1 - fx) + fy) / 2,
                 "tr": (fx + (1 - fy)) / 2, "tl": ((1 - fx) + (1 - fy)) / 2}[direction]
            r = rmax * max(0.0, t - 0.35) / 0.65
            if r > 0.6:
                ox = (step // 2) if yi % 2 else 0
                d.ellipse((x + ox - r, y - r, x + ox + r, y + r), fill=color)


def _streaks(base, seed=7, n=9, region=None, colors=((255, 140, 30), (255, 90, 10), (255, 190, 60))):
    """Éclats orange diagonaux, façon affiche manga."""
    rnd = random.Random(seed)
    W, H = base.size
    layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for i in range(n):
        corner = i % 4
        L = rnd.randint(260, 520)
        T = rnd.randint(14, 44)
        ang = rnd.uniform(0.35, 0.75)
        if corner == 0:
            ox, oy, sx, sy = 0, rnd.randint(40, H // 2), 1, -1
        elif corner == 1:
            ox, oy, sx, sy = W, rnd.randint(40, H // 2), -1, -1
        elif corner == 2:
            ox, oy, sx, sy = 0, H - rnd.randint(40, H // 3), 1, 1
        else:
            ox, oy, sx, sy = W, H - rnd.randint(40, H // 3), -1, 1
        ex, ey = ox + sx * L * math.cos(ang), oy + sy * L * math.sin(ang)
        nx, ny = -(ey - oy), (ex - ox)
        nl = math.hypot(nx, ny) or 1
        nx, ny = nx / nl * T, ny / nl * T
        col = colors[i % len(colors)]
        d.polygon([(ox + nx, oy + ny), (ox - nx, oy - ny), (ex, ey)], fill=col + (235,))
    base.paste(layer, (0, 0), layer)


def _crown(d, cx, cy, w, color, edge=(60, 35, 0)):
    h = w * 0.62
    x0, x1 = cx - w / 2, cx + w / 2
    yb, yt = cy + h / 2, cy - h / 2
    pts = [(x0, yb), (x0, yt + h * 0.25), (x0 + w * 0.2, yt + h * 0.55), (cx - w * 0.12, yt + h * 0.05),
           (cx, yt), (cx + w * 0.12, yt + h * 0.05), (x1 - w * 0.2, yt + h * 0.55), (x1, yt + h * 0.25), (x1, yb)]
    d.polygon(pts, fill=color, outline=edge)
    d.line(pts + [pts[0]], fill=edge, width=3, joint="curve")
    for (px, py) in [(x0, yt + h * 0.25), (cx, yt), (x1, yt + h * 0.25)]:
        d.ellipse((px - 6, py - 6, px + 6, py + 6), fill=(255, 245, 200), outline=edge, width=2)
    d.rectangle((x0, yb - h * 0.14, x1, yb), fill=tuple(max(0, c - 40) for c in color), outline=edge, width=2)


def _trophy(d, cx, cy, s, color=GOLD, edge=(90, 50, 0)):
    d.polygon([(cx - s * 0.5, cy - s * 0.55), (cx + s * 0.5, cy - s * 0.55), (cx + s * 0.38, cy + s * 0.05),
               (cx + s * 0.12, cy + s * 0.25), (cx - s * 0.12, cy + s * 0.25), (cx - s * 0.38, cy + s * 0.05)],
              fill=color, outline=edge)
    for sx in (-1, 1):
        d.arc((cx + sx * s * 0.42 - s * 0.2, cy - s * 0.5, cx + sx * s * 0.42 + s * 0.2, cy - s * 0.05),
              0, 360, fill=color, width=max(2, int(s * 0.08)))
    d.rectangle((cx - s * 0.06, cy + s * 0.25, cx + s * 0.06, cy + s * 0.42), fill=color, outline=edge)
    d.rounded_rectangle((cx - s * 0.28, cy + s * 0.42, cx + s * 0.28, cy + s * 0.55), radius=3, fill=color, outline=edge)


def _telegram_icon(base, cx, cy, r):
    m = _circle_mask(r * 2)
    disc = _vgrad((r * 2, r * 2), (64, 182, 240), (28, 140, 214))
    base.paste(disc, (cx - r, cy - r), m)
    d = ImageDraw.Draw(base)
    s = r / 40
    d.polygon([(cx - 22 * s, cy - 2 * s), (cx + 24 * s, cy - 20 * s), (cx + 14 * s, cy + 22 * s),
               (cx - 2 * s, cy + 8 * s), (cx - 8 * s, cy + 20 * s), (cx - 10 * s, cy + 6 * s)], fill=WHITE)
    d.line([(cx - 10 * s, cy + 6 * s), (cx + 20 * s, cy - 14 * s)], fill=(190, 225, 245), width=max(1, int(2 * s)))


def _footer_banner(img, box, text1, text2_parts):
    """Bandeau noir bordé d'orange + icône Telegram (affiche manga)."""
    x0, y0, x1, y1 = box
    _shadow(img, box, radius=34, blur=12)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(box, radius=34, fill=PANEL, outline=ORANGE, width=5)
    _telegram_icon(img, x0 + 62, (y0 + y1) // 2, 36)
    d = ImageDraw.Draw(img)
    f1 = _fit_text(d, text1, "body", x1 - x0 - 150, 30, 18)
    _text(d, ((x0 + 110 + x1) // 2, y0 + (y1 - y0) * 0.34), text1, f1, WHITE, 0, anchor="mm")
    f2 = _fit_text(d, "".join(t for t, _ in text2_parts), "body", x1 - x0 - 150, 30, 18)
    total = sum(d.textlength(t, font=f2) for t, _ in text2_parts)
    x = (x0 + 110 + x1) / 2 - total / 2
    for t, col in text2_parts:
        d.text((x, y0 + (y1 - y0) * 0.70), t, font=f2, fill=col, anchor="lm")
        x += d.textlength(t, font=f2)


def _good_luck(img, box):
    x0, y0, x1, y1 = box
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    sk = 26
    d.polygon([(x0 + sk, y0), (x1, y0), (x1 - sk, y1), (x0, y1)], fill=(14, 12, 22, 245), outline=(255, 160, 40, 255))
    d.line([(x0 + sk, y0), (x1, y0), (x1 - sk, y1), (x0, y1), (x0 + sk, y0)], fill=(255, 140, 30, 255), width=4)
    img.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(img)
    f = _fit_text(d, "Bonne chance", "title", x1 - x0 - 70, 38, 20)
    _text(d, ((x0 + x1) // 2, y0 + (y1 - y0) * 0.30), "Bonne chance", f, WHITE)
    f = _fit_text(d, "à tous !", "title", x1 - x0 - 70, 50, 22)
    _text(d, ((x0 + x1) // 2 + 10, y0 + (y1 - y0) * 0.72), "à tous !", f, GOLD)


def _title_block(img, x, y, scale=1.0, tilt=0):
    """« QUIZ / ANIME » en grosses lettres."""
    layer = Image.new("RGBA", (int(560 * scale), int(300 * scale)), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    f1 = _font("title", int(150 * scale))
    f2 = _font("title", int(138 * scale))
    _text(d, (int(18 * scale), int(142 * scale)), "QUIZ", f1, GOLD, int(9 * scale), (60, 25, 0), anchor="ls")
    _text(d, (int(30 * scale), int(274 * scale)), "ANIME", f2, WHITE, int(9 * scale), (30, 20, 40), anchor="ls")
    if tilt:
        layer = layer.rotate(tilt, resample=Image.BICUBIC, expand=True)
    img.paste(layer, (x, y), layer)


# ------------------------------------------------------------------
# AFFICHE DE QUESTION
# ------------------------------------------------------------------
def render_question_card(image_bytes, qtype, choices=None, subtitle=("Devinez le", "personnage !"),
                         clue_lines=None, banner=("ÉCRIS LE NOM DU PERSONNAGE", "dans le groupe, le plus vite possible !")):
    """
    qtype   : "anime" (4 choix A-D) ou "perso" (réponse écrite)
    choices : liste de 4 textes pour qtype == "anime"
    image_bytes : portrait/capture (ou None → on affiche des indices à la place)
    clue_lines  : liste de phrases quand il n'y a pas d'image
    """
    W = H = 1080
    pic = _open(image_bytes)

    # --- fond
    bg = _vgrad((W, H), (28, 24, 40), (10, 9, 16))
    if pic is not None:
        blur = _cover(pic, W, H).filter(ImageFilter.GaussianBlur(26))
        blur = Image.blend(bg, ImageOps.autocontrast(blur), 0.22)
        bg = blur
    img = bg.convert("RGB")
    _halftone(img, (0, 780, 420, 1080), (46, 42, 62), direction="bl")
    _halftone(img, (660, 0, 1080, 300), (46, 42, 62), direction="tr")
    _streaks(img, seed=11)
    d = ImageDraw.Draw(img)

    # --- titre
    _title_block(img, 40, 28, 0.82, tilt=3)
    d = ImageDraw.Draw(img)
    # pastille « Devinez le personnage ! »
    pill = (560, 62, 1040, 214)
    _shadow(img, pill, radius=70, blur=10)
    d = ImageDraw.Draw(img)
    d.rounded_rectangle(pill, radius=70, fill=INK, outline=WHITE, width=5)
    f = _fit_text(d, subtitle[0], "title", 380, 62, 28)
    _text(d, (800, 106), subtitle[0], f, WHITE)
    f = _fit_text(d, subtitle[1], "title", 400, 74, 28)
    _text(d, (800, 166), subtitle[1], f, GOLD)

    # « ? » décoratifs
    for (qx, qy, col, sz) in [(78, 430, ORANGE, 150), (66, 600, WHITE, 130), (1010, 400, ORANGE, 150), (1022, 590, WHITE, 120)]:
        _text(d, (qx, qy), "?", _font("title", sz), col, 8, INK)

    # --- cadre image
    fx0, fy0, fx1, fy1 = 150, 238, 930, 672
    fw, fh = fx1 - fx0, fy1 - fy0
    _shadow(img, (fx0, fy0, fx1, fy1), radius=34, blur=18, offset=(0, 10), alpha=190)
    border = _hgrad((fw + 16, fh + 16), (255, 170, 50), (255, 96, 10))
    img.paste(border, (fx0 - 8, fy0 - 8), _rr_mask((fw + 16, fh + 16), 40))
    inner = Image.new("RGB", (fw, fh), (255, 255, 255))
    img.paste(inner, (fx0, fy0), _rr_mask((fw, fh), 34))
    content = Image.new("RGB", (fw - 12, fh - 12), (20, 20, 30))
    if pic is not None:
        content.paste(_cover(pic, fw - 12, fh - 12).filter(ImageFilter.GaussianBlur(18)), (0, 0))
        dark = Image.new("RGB", content.size, (0, 0, 0))
        content = Image.blend(content, dark, 0.28)
        fg = _contain(pic, fw - 40, fh - 20)
        content.paste(fg, ((content.width - fg.width) // 2, (content.height - fg.height) // 2))
    else:
        content = _hgrad(content.size, (40, 30, 80), (90, 40, 120))
        cd = ImageDraw.Draw(content)
        _text(cd, (content.width // 2, 62), "INDICES", _font("title", 54), GOLD, 4, INK)
        lines = list(clue_lines or ["Personnage mystère…"])[:3]
        y = 150
        for i, ln in enumerate(lines, 1):
            words, cur, rows = ln.split(), "", []
            f = _font("body", 30)
            for w_ in words:
                t = (cur + " " + w_).strip()
                if cd.textlength(t, font=f) > content.width - 120 and cur:
                    rows.append(cur)
                    cur = w_
                else:
                    cur = t
            rows.append(cur)
            cd.ellipse((34, y - 22, 78, y + 22), fill=ORANGE)
            _text(cd, (56, y), str(i), _font("title", 34), WHITE, 2, INK)
            for r_ in rows[:3]:
                cd.text((100, y), r_, font=f, fill=WHITE, anchor="lm")
                y += 40
            y += 36
    img.paste(content, (fx0 + 6, fy0 + 6), _rr_mask(content.size, 30))
    d = ImageDraw.Draw(img)

    # --- réponses
    if qtype == "anime":
        letters = "ABCD"
        boxes = [(62, 706, 530, 800), (550, 706, 1018, 800), (62, 818, 530, 912), (550, 818, 1018, 912)]
        for i, bx in enumerate(boxes):
            txt = clean_name((choices or ["", "", "", ""])[i] if i < len(choices or []) else "", 34)
            _shadow(img, bx, radius=44, blur=8, offset=(0, 6), alpha=170)
            d = ImageDraw.Draw(img)
            d.rounded_rectangle(bx, radius=44, fill=PANEL, outline=ORANGE, width=5)
            cx, cy = bx[0] + 50, (bx[1] + bx[3]) // 2
            d.ellipse((cx - 38, cy - 38, cx + 38, cy + 38), fill=ORANGE, outline=GOLD, width=4)
            _text(d, (cx, cy + 2), letters[i], _font("title", 52), WHITE, 4, (90, 30, 0))
            f = _fit_text(d, txt, "body", bx[2] - bx[0] - 150, 32, 16)
            _text(d, (bx[0] + 100 + (bx[2] - bx[0] - 120) / 2, cy + 1), txt, f, WHITE)
    else:
        bx = (62, 706, 1018, 912)
        _shadow(img, bx, radius=44, blur=10, offset=(0, 8), alpha=170)
        d = ImageDraw.Draw(img)
        d.rounded_rectangle(bx, radius=44, fill=PANEL, outline=ORANGE, width=5)
        # crayon
        px, py = bx[0] + 90, 809
        d.ellipse((px - 52, py - 52, px + 52, py + 52), fill=ORANGE, outline=GOLD, width=4)
        d.polygon([(px - 22, py + 22), (px - 26, py + 30), (px - 14, py + 26)], fill=WHITE)
        d.polygon([(px - 22, py + 22), (px - 14, py + 26), (px + 22, py - 10), (px + 14, py - 18)], fill=WHITE)
        d.polygon([(px + 14, py - 18), (px + 22, py - 10), (px + 28, py - 16), (px + 20, py - 24)], fill=GOLD)
        tx = (px + 52 + bx[2]) / 2 + 10
        f = _fit_text(d, banner[0], "title", bx[2] - px - 110, 62, 26)
        _text(d, (tx, 776), banner[0], f, GOLD, 3, INK)
        f = _fit_text(d, banner[1], "body", bx[2] - px - 110, 30, 16)
        _text(d, (tx, 846), banner[1], f, WHITE)

    # --- pied
    _footer_banner(img, (36, 940, 770, 1044), "Réponds vite : plus tu es rapide,",
                   [("plus tu ", WHITE), ("gagnes de points", GOLD), (" !", WHITE)])
    _good_luck(img, (800, 946, 1048, 1048))
    return _to_jpeg(img)


# ------------------------------------------------------------------
# CLASSEMENT
# ------------------------------------------------------------------
def _sky(W, H, seed=3):
    img = _vgrad((W, H), (34, 72, 196), (96, 40, 170)).convert("RGBA")
    rnd = random.Random(seed)
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((W // 2 - 420, 120, W // 2 + 420, 760), fill=(255, 220, 140, 150))
    glow = glow.filter(ImageFilter.GaussianBlur(120))
    img.alpha_composite(glow)
    # rayons
    rays = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rays)
    cx, cy = W // 2, 420
    for k in range(18):
        a0 = k * (2 * math.pi / 18)
        a1 = a0 + 0.12
        rd.polygon([(cx, cy), (cx + 1500 * math.cos(a0), cy + 1500 * math.sin(a0)),
                    (cx + 1500 * math.cos(a1), cy + 1500 * math.sin(a1))], fill=(255, 255, 255, 22))
    img.alpha_composite(rays)
    # pétales / fleurs roses
    petals = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    pd = ImageDraw.Draw(petals)
    for _ in range(70):
        side = rnd.random()
        x = rnd.randint(-40, 220) if side < 0.5 else rnd.randint(W - 240, W + 40)
        y = rnd.randint(-20, H - 220)
        r = rnd.randint(14, 44)
        col = rnd.choice([(255, 170, 215, 190), (255, 140, 200, 180), (255, 205, 230, 190), (240, 120, 190, 170)])
        pd.ellipse((x - r, y - r * 0.7, x + r, y + r * 0.7), fill=col)
    petals = petals.filter(ImageFilter.GaussianBlur(3))
    img.alpha_composite(petals)
    return img.convert("RGB")


def _avatar_tile(avatar_bytes, name, size, ring=GOLD, rounded=True, seed=0, rw=6):
    """Portrait d'un joueur : photo Telegram, sinon initiale sur fond coloré."""
    w, h = size
    pic = _open(avatar_bytes)
    palette = [((255, 120, 60), (200, 40, 90)), ((70, 160, 255), (60, 60, 200)), ((70, 210, 150), (20, 130, 120)),
               ((190, 110, 255), (110, 50, 190)), ((255, 190, 60), (230, 100, 30))]
    if pic is not None:
        tile = _cover(pic, w, h)
    else:
        c1, c2 = palette[seed % len(palette)]
        tile = _vgrad((w, h), c1, c2)
        d = ImageDraw.Draw(tile)
        ch = (clean_name(name, 2)[:1] or "?").upper()
        _text(d, (w // 2, h // 2), ch, _font("title", int(min(w, h) * 0.55)), WHITE, 4, (40, 20, 60))
    out = Image.new("RGBA", (w + 2 * rw, h + 2 * rw), (0, 0, 0, 0))
    ringimg = Image.new("RGB", (w + 2 * rw, h + 2 * rw), ring)
    if rounded:
        out.paste(ringimg, (0, 0), _rr_mask((w + 2 * rw, h + 2 * rw), 26))
        out.paste(tile, (rw, rw), _rr_mask((w, h), 22))
    else:
        d = min(w, h)
        out.paste(ringimg, (0, 0), _circle_mask(d + 2 * rw))
        out.paste(tile.resize((d, d)), (rw, rw), _circle_mask(d))
    return out


def render_leaderboard_card(rows, avatars=None, period_label="Cette semaine", footer_hint="Classement complet en privé avec le bot"):
    """
    rows    : liste de (nom, points) triée, jusqu'à 10 entrées
    avatars : liste (même ordre) de bytes ou None
    """
    W, H = 1080, 1440
    rows = list(rows)[:10]
    avatars = list(avatars or []) + [None] * (10 - len(avatars or []))
    img = _sky(W, H)
    _streaks(img, seed=5, n=0)
    d = ImageDraw.Draw(img)

    # titre + bandeau
    _title_block(img, 30, 14, 0.78, tilt=3)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.polygon([(560, 36), (1056, 14), (1040, 172), (540, 190)], fill=(12, 10, 24, 245))
    ld.line([(560, 36), (1056, 14), (1040, 172), (540, 190), (560, 36)], fill=(255, 150, 30, 255), width=4)
    img.paste(layer, (0, 0), layer)
    d = ImageDraw.Draw(img)
    f = _fit_text(d, "CLASSEMENT", "title", 440, 84, 30)
    _text(d, (800, 80), "CLASSEMENT", f, GOLD, 3, (60, 25, 0))
    f = _fit_text(d, f"— {period_label} —", "body", 400, 30, 16)
    _text(d, (796, 144), f"— {period_label} —", f, WHITE)

    # podium (ordre gauche→droite : 2e, 1er, 3e)
    slots = [(1, 205, 330, (205, 215, 235), (140, 150, 175), 2),
             (0, 540, 270, GOLD, (214, 140, 10), 1),
             (2, 875, 340, (230, 150, 100), (150, 80, 40), 3)]
    ped_top = {1: 565, 0: 520, 2: 580}
    for idx, cx, base_y, c_top, c_bot, rank in slots:
        row = rows[idx] if idx < len(rows) else None
        big = idx == 0
        aw, ah = (250, 280) if big else (205, 235)
        ptop = ped_top[idx]
        # piédestal
        pw = 300 if big else 260
        ped_box = (cx - pw // 2, ptop, cx + pw // 2, 775)
        ped = _vgrad((pw, 775 - ptop), c_top, c_bot)
        _shadow(img, ped_box, radius=18, blur=14, offset=(0, 10), alpha=160)
        img.paste(ped, (ped_box[0], ped_box[1]), _rr_mask(ped.size, 18))
        d = ImageDraw.Draw(img)
        # avatar
        tile = _avatar_tile(avatars[idx] if row else None, row[0] if row else "?", (aw, ah), ring=c_top, rounded=True, seed=idx) \
            if row else None
        ay = ptop - ah - 6
        if tile is not None:
            _shadow(img, (cx - aw // 2, ay, cx + aw // 2, ay + ah), radius=26, blur=16, offset=(0, 12), alpha=170)
            img.paste(tile, (cx - tile.width // 2, ay - 6), tile)
        else:
            d.rounded_rectangle((cx - aw // 2, ay, cx + aw // 2, ay + ah), radius=26, fill=(20, 24, 70), outline=c_top, width=6)
            _text(d, (cx, ay + ah // 2), "?", _font("title", 120), c_top, 4, INK)
        d = ImageDraw.Draw(img)
        # couronne
        _crown(d, cx, ay - 14, 120 if big else 92, c_top)
        # rang
        rk = {1: "1er", 2: "2e", 3: "3e"}[rank]
        _text(d, (cx, ptop + 58), rk, _font("title", 120 if big else 92), WHITE, 7, (70, 40, 10) if big else (45, 50, 80))
        # plaque nom + points
        plate = (cx - pw // 2 + 18, ptop + 112, cx + pw // 2 - 18, ptop + 112 + 82)
        d.rounded_rectangle(plate, radius=16, fill=INK, outline=c_top, width=3)
        nm = clean_name(row[0], 14) if row else "—"
        f = _fit_text(d, nm, "body", plate[2] - plate[0] - 20, 28, 14)
        _text(d, ((plate[0] + plate[2]) // 2, plate[1] + 26), nm, f, WHITE)
        pts = f"{int(row[1])} pts" if row else "—"
        _trophy(d, plate[0] + 40, plate[1] + 58, 30, c_top)
        f = _fit_text(d, pts, "title", plate[2] - plate[0] - 100, 36, 18)
        _text(d, ((plate[0] + plate[2]) // 2 + 20, plate[1] + 58), pts, f, GOLD if big else c_top)

    # liste 4 → 10 : une carte par joueur (rang · photo · nom + barre · points)
    lx0, lx1 = 30, 800
    ly0, ly1 = 795, 1255
    gap = 9
    rh = (ly1 - ly0) / 7
    top_pts = max([int(r[1]) for r in rows] + [1])
    for i in range(7):
        pos = i + 3
        y0 = int(ly0 + i * rh)
        y1 = int(ly0 + (i + 1) * rh) - gap
        ch = y1 - y0
        cy = (y0 + y1) // 2
        row = rows[pos] if pos < len(rows) else None
        size = (lx1 - lx0, ch)
        _shadow(img, (lx0, y0, lx1, y1), radius=18, blur=8, offset=(0, 5), alpha=150 if row else 70)
        if row:
            card = _hgrad(size, (36, 44, 128), (14, 14, 54))
        else:
            card = Image.new("RGB", size, (14, 16, 56))
        img.paste(card, (lx0, y0), _rr_mask(size, 18))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((lx0, y0, lx1, y1), radius=18, outline=(90, 130, 255) if row else (55, 65, 140), width=2)
        # médaillon du rang
        bx = lx0 + 42
        d.ellipse((bx - 27, cy - 27, bx + 27, cy + 27), fill=(255, 140, 30), outline=(255, 222, 120), width=3)
        d.ellipse((bx - 20, cy - 20, bx + 20, cy + 20), outline=(255, 190, 90), width=1)
        num = str(pos + 1)
        _text(d, (bx, cy + 1), num, _font("title", 34 if len(num) == 1 else 28), WHITE, 3, (95, 40, 0))
        if not row:
            d.text((lx0 + 108, cy), "— place libre —", font=_font("body", 22), fill=(95, 100, 150), anchor="lm")
            continue
        # photo ronde
        aw = ch - 14
        av = _avatar_tile(avatars[pos], row[0], (aw, aw), ring=GOLD, rounded=False, seed=pos, rw=3)
        ax = lx0 + 84
        img.paste(av, (ax, cy - av.height // 2), av)
        d = ImageDraw.Draw(img)
        # nom + barre de progression
        nx = ax + av.width + 16
        nm = clean_name(row[0], 22)
        f = _fit_text(d, nm, "body", 330, 28, 15)
        d.text((nx, cy - 9), nm, font=f, fill=WHITE, anchor="lm")
        bar_w, bar_y = 300, cy + 15
        d.rounded_rectangle((nx, bar_y - 3, nx + bar_w, bar_y + 3), radius=3, fill=(40, 48, 118))
        fill_w = max(10, int(bar_w * int(row[1]) / top_pts))
        d.rounded_rectangle((nx, bar_y - 3, nx + fill_w, bar_y + 3), radius=3, fill=ORANGE)
        # pastille des points
        pw, ph = 176, 40
        px1 = lx1 - 14
        px0 = px1 - pw
        d.rounded_rectangle((px0, cy - ph // 2, px1, cy + ph // 2), radius=ph // 2, fill=INK, outline=(255, 150, 30), width=2)
        _trophy(d, px0 + 28, cy, 21)
        pts = f"{int(row[1])} pts"
        f = _fit_text(d, pts, "title", pw - 70, 30, 16)
        _text(d, (px1 - 18, cy + 1), pts, f, GOLD, anchor="rm")

    # « Et toi ? »
    _text(d, (945, 850), "Et toi ?", _font("title", 76), GOLD, 5, (60, 25, 0))
    for k, ln in enumerate(["Montre ton", "niveau et grimpe", "dans le", "classement !"]):
        fnt = _font("title", 38)
        _text(d, (945, 920 + k * 46), ln, fnt, GOLD if k >= 2 else WHITE, 3, INK)
    _trophy(d, 945, 1125, 80)

    # pied
    _footer_banner(img, (30, 1286, 800, 1406), "Rejoins notre groupe Telegram",
                   [("pour participer aux ", WHITE), ("prochains Quiz", GOLD), (" !", WHITE)])
    _good_luck(img, (820, 1290, 1052, 1402))
    return _to_jpeg(img)
