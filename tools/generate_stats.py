#!/usr/bin/env python3
import json
import math
import os
import random
import urllib.error
import urllib.request
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
USER = "Plintor"
OUT_PNG = ROOT / "assets" / "stats.png"
OUT_JSON = ROOT / "assets" / "stats.json"
AVATAR = ROOT / "assets" / "avatar.png"
PHOTO = ROOT / "assets" / "banner.jpg"
FONT_DIR = ROOT / "tools" / "fonts"

W, H = 1600, 420
PURPLE = (139, 92, 246)
PURPLE_LIGHT = (167, 139, 250)
TEXT = (243, 236, 255)
MUTED = (201, 193, 232)
DIM = (139, 127, 184)
BG = (18, 8, 38)

FONTS = {
    "PressStart2P-Regular.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/pressstart2p/PressStart2P-Regular.ttf",
    "Jersey10.ttf": "https://raw.githubusercontent.com/google/fonts/main/ofl/jersey10/Jersey10-Regular.ttf",
}


def fetch(url: str, token: str | None = None):
    headers = {"User-Agent": "plintor-profile-card", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def collect() -> dict:
    token = os.environ.get("GITHUB_TOKEN") or None
    user = fetch(f"https://api.github.com/users/{USER}", token)
    repos = fetch(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner", token)
    commits = fetch(f"https://api.github.com/search/commits?q=author:{USER}&per_page=1", token)

    first_year = int(user["created_at"][:4])
    current_year = datetime.now(timezone.utc).year
    days = []
    contributions = 0
    for year in range(first_year, current_year + 1):
        year_data = fetch(f"https://github-contributions-api.jogruber.de/v4/{USER}?y={year}")
        days.extend((d["date"], d["count"]) for d in year_data["contributions"])
        contributions += sum(year_data["total"].values())

    days.sort()
    months: dict[str, int] = {}
    for date, count in days:
        months[date[:7]] = months.get(date[:7], 0) + count

    return {
        "login": user["login"],
        "repos": user["public_repos"],
        "stars": sum(r["stargazers_count"] for r in repos),
        "commits": commits["total_count"],
        "contributions_total": contributions,
        "since": first_year,
        "months": months,
    }


def load_data() -> dict:
    try:
        data = collect()
        OUT_JSON.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        print(f"fetched live data: {data['contributions_total']} total contributions")
        return data
    except (urllib.error.URLError, KeyError, ValueError, TimeoutError) as exc:
        print(f"live data unavailable ({exc}); using cached stats.json")
        return json.loads(OUT_JSON.read_text(encoding="utf-8"))


def ensure_fonts() -> None:
    FONT_DIR.mkdir(parents=True, exist_ok=True)
    for name, url in FONTS.items():
        path = FONT_DIR / name
        if not path.exists():
            print(f"downloading {name}")
            urllib.request.urlretrieve(url, path)


def ps2p(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / "PressStart2P-Regular.ttf"), size)


def pixel(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONT_DIR / "Jersey10.ttf"), size)


def background() -> Image.Image:
    photo = Image.open(PHOTO).convert("RGB")
    scale = max(W / photo.width, H / photo.height)
    pw, ph = round(photo.width * scale), round(photo.height * scale)
    tex = photo.resize((pw, ph), Image.LANCZOS).crop(
        ((pw - W) // 2, (ph - H) // 2, (pw - W) // 2 + W, (ph - H) // 2 + H)
    )
    tex = tex.filter(ImageFilter.GaussianBlur(6))
    tex = ImageEnhance.Brightness(tex).enhance(0.7)
    base = Image.new("RGB", (W, H), BG)
    return Image.blend(base, tex, 0.38).convert("RGBA")


def frame(canvas: Image.Image) -> Image.Image:
    ov = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(ov, "RGBA")
    d.rounded_rectangle((14, 14, W - 15, H - 15), radius=12, outline=PURPLE + (150,), width=2)
    d.rounded_rectangle((20, 20, W - 21, H - 21), radius=9, outline=(139, 92, 246, 55), width=1)
    bl = 26
    for cx, cy, dx, dy in [
        (34, 34, 1, 1),
        (W - 35, 34, -1, 1),
        (34, H - 35, 1, -1),
        (W - 35, H - 35, -1, -1),
    ]:
        d.line([(cx + dx * bl, cy), (cx, cy), (cx, cy + dy * bl)], fill=PURPLE_LIGHT + (230,), width=3)
    return Image.alpha_composite(canvas, ov)


def spaced(draw, x, y, text, font, fill, spacing):
    for ch in text:
        draw.text((x, y), ch, font=font, fill=fill, anchor="lm")
        x += font.getlength(ch) + spacing


def draw_tile(draw, x, y, w, h, value, label):
    draw.rounded_rectangle((x, y, x + w, y + h), radius=10, fill=(26, 12, 52, 210),
                           outline=(124, 92, 214, 235), width=2)
    draw.text((x + w / 2, y + 40), str(value), font=ps2p(40), fill=TEXT + (255,), anchor="mm")
    draw.text((x + w / 2, y + 78), label, font=pixel(30), fill=DIM + (255,), anchor="mm")


def smooth_values(values: list[int], sigma: float = 1.4) -> list[float]:
    radius = max(1, round(sigma * 2))
    weights = [math.exp(-(k * k) / (2 * sigma * sigma)) for k in range(-radius, radius + 1)]
    total = sum(weights)
    last = len(values) - 1
    smooth = []
    for i, _ in enumerate(values):
        acc = 0.0
        for k in range(-radius, radius + 1):
            acc += values[min(last, max(0, i + k))] * weights[k + radius]
        smooth.append(acc / total)
    return smooth


def smooth_path(points: list[tuple[float, float]], samples: int = 32) -> list[tuple[float, float]]:
    if len(points) < 3:
        return points
    ext = [points[0]] + points + [points[-1]]
    out = []
    for i in range(len(points) - 1):
        p0, p1, p2, p3 = ext[i], ext[i + 1], ext[i + 2], ext[i + 3]
        for j in range(samples):
            t = j / samples
            t2, t3 = t * t, t * t * t
            x = 0.5 * (2 * p1[0] + (-p0[0] + p2[0]) * t
                       + (2 * p0[0] - 5 * p1[0] + 4 * p2[0] - p3[0]) * t2
                       + (-p0[0] + 3 * p1[0] - 3 * p2[0] + p3[0]) * t3)
            y = 0.5 * (2 * p1[1] + (-p0[1] + p2[1]) * t
                       + (2 * p0[1] - 5 * p1[1] + 4 * p2[1] - p3[1]) * t2
                       + (-p0[1] + 3 * p1[1] - 3 * p2[1] + p3[1]) * t3)
            out.append((x, y))
    out.append(points[-1])
    return out


def draw_chart(canvas, data):
    d = ImageDraw.Draw(canvas, "RGBA")
    x0, x1 = 72, W - 72
    top, base = 262, 340

    months = data["months"]
    keys = sorted(months)
    raw = [months[k] for k in keys]
    smoothed = smooth_values(raw)
    values = [(value + smooth) / 2 for value, smooth in zip(raw, smoothed)]
    peak = max(values) or 1

    for frac in (0.0, 0.5, 1.0):
        gy = base - (base - top) * frac
        d.line([(x0, gy), (x1, gy)], fill=(139, 92, 246, 40), width=1)

    step = (x1 - x0) / (len(values) - 1) if len(values) > 1 else 0
    pts = [(x0 + i * step, base - (base - top) * (v / peak) ** 0.8) for i, v in enumerate(values)]
    curve = [(x, min(base, max(top, y))) for x, y in smooth_path(pts)]

    grad = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(top, base + 1):
        t = (y - top) / (base - top)
        gd.line([(0, y), (W, y)], fill=PURPLE + (int(150 * (1 - t) ** 1.4 + 12),))
    mask = Image.new("L", canvas.size, 0)
    ImageDraw.Draw(mask).polygon(curve + [(x1, base), (x0, base)], fill=255)
    canvas.alpha_composite(Image.composite(grad, Image.new("RGBA", canvas.size, (0, 0, 0, 0)), mask))

    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).line(curve, fill=PURPLE + (110,), width=9)
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(7)))
    d.line(curve, fill=PURPLE_LIGHT + (255,), width=3)

    lx, ly = pts[-1]
    d.ellipse((lx - 5, ly - 5, lx + 5, ly + 5), fill=TEXT + (255,))
    d.ellipse((lx - 9, ly - 9, lx + 9, ly + 9), outline=PURPLE_LIGHT + (180,), width=2)
    peak_idx = values.index(peak)
    px, py = pts[peak_idx]
    d.ellipse((px - 4, py - 4, px + 4, py + 4), fill=TEXT + (255,))

    prev = None
    for i, key in enumerate(keys):
        year = key[:4]
        if year == prev:
            continue
        prev = year
        px = x0 + i * step
        if px > x1 - 30:
            continue
        d.text((px, 364), year, font=pixel(20), fill=DIM + (255,), anchor="lm")


def load_avatar() -> Image.Image | None:
    if AVATAR.exists():
        return Image.open(AVATAR).convert("RGB")
    try:
        req = urllib.request.Request(
            f"https://github.com/{USER}.png?size=240", headers={"User-Agent": "plintor-profile-card"}
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            raw = r.read()
        AVATAR.write_bytes(raw)
        return Image.open(BytesIO(raw)).convert("RGB")
    except (urllib.error.URLError, OSError, TimeoutError) as exc:
        print(f"avatar unavailable ({exc})")
        return None


def paste_avatar(canvas: Image.Image, avatar: Image.Image) -> None:
    size = 108
    x, y = 72, 82
    img = avatar.resize((size, size), Image.LANCZOS)
    mask = Image.new("L", (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 4 - 1, size * 4 - 1), fill=255)
    mask = mask.resize((size, size), Image.LANCZOS)

    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(glow).ellipse((x - 8, y - 8, x + size + 8, y + size + 8), fill=PURPLE + (120,))
    canvas.alpha_composite(glow.filter(ImageFilter.GaussianBlur(10)))

    canvas.paste(img, (x, y), mask)
    d = ImageDraw.Draw(canvas, "RGBA")
    d.ellipse((x - 3, y - 3, x + size + 3, y + size + 3), outline=PURPLE_LIGHT + (230,), width=3)
    d.ellipse((x - 9, y - 9, x + size + 9, y + size + 9), outline=PURPLE + (90,), width=1)


def render(data: dict) -> Image.Image:
    random.seed(7)
    canvas = background()
    d = ImageDraw.Draw(canvas, "RGBA")

    for _ in range(60):
        x, y = random.randint(40, W - 40), random.randint(30, H - 30)
        alpha = random.choice([30, 45, 60])
        d.rectangle((x, y, x + 1, y + 1), fill=(200, 180, 255, alpha))

    canvas = frame(canvas)
    d = ImageDraw.Draw(canvas, "RGBA")

    avatar = load_avatar()
    name_x = 72
    d.text((72, 58), ">", font=ps2p(16), fill=PURPLE_LIGHT + (255,), anchor="lm")
    d.text((72 + ps2p(16).getlength("> "), 58), "github_stats();", font=ps2p(16), fill=MUTED + (255,), anchor="lm")
    if avatar is not None:
        paste_avatar(canvas, avatar)
        d = ImageDraw.Draw(canvas, "RGBA")
        name_x = 210
    d.text((name_x, 96), f"@{data['login']}", font=ps2p(48), fill=TEXT + (255,), anchor="la")
    spaced(d, name_x + 2, 174, "SOFTWARE DEVELOPER", pixel(30), (217, 203, 247, 255), 6)

    tiles = [
        (data["contributions_total"], "Contributions"),
        (data["commits"], "Commits"),
        (data["repos"], "Repositories"),
        (data["stars"], "Stars"),
    ]
    tw, th, gap = 190, 104, 16
    tx = W - 72 - (tw * 4 + gap * 3)
    for value, label in tiles:
        draw_tile(d, tx, 84, tw, th, value, label)
        tx += tw + gap

    d.line([(72, 226), (W - 72, 226)], fill=(139, 92, 246, 70), width=1)
    d.text((72, 240), "> activity", font=ps2p(14), fill=PURPLE_LIGHT + (255,), anchor="lm")
    d.text(
        (W - 72, 240),
        f"{data['contributions_total']} contributions · since {data.get('since', 2022)}",
        font=pixel(30),
        fill=MUTED + (255,),
        anchor="rm",
    )
    draw_chart(canvas, data)

    return canvas.convert("RGB")


def main() -> None:
    ensure_fonts()
    data = load_data()
    render(data).save(OUT_PNG, optimize=True)
    print(f"wrote {OUT_PNG.relative_to(ROOT)} ({OUT_PNG.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
