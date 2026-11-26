"""Render the house newspaper as a 600x800 8-bit greyscale PNG for a Kindle 4."""
import math
import os
from datetime import date, datetime

from PIL import Image, ImageDraw, ImageFont

W, H = 600, 800
M = 18  # outer margin
BLACK, DARK, MID, LIGHT, WHITE = 0, 60, 120, 205, 255

FONT_DIR = os.path.join(os.path.dirname(__file__), "fonts")
_cache = {}


def font(name, size, variation=None):
    key = (name, size, variation)
    if key not in _cache:
        f = ImageFont.truetype(os.path.join(FONT_DIR, name), size)
        if variation:
            try:
                f.set_variation_by_name(variation)
            except Exception:
                pass
        _cache[key] = f
    return _cache[key]


def F_MAST(s): return font("UnifrakturMaguntia-Book.ttf", s)
def F_HEAD(s): return font("PT_Serif-Web-Bold.ttf", s)
def F_BODY(s): return font("PT_Serif-Web-Regular.ttf", s)
def F_ITAL(s): return font("PT_Serif-Web-Italic.ttf", s)
def F_LABEL(s): return font("Oswald.ttf", s, "Medium")
def F_BIG(s): return font("PlayfairDisplay.ttf", s, "Bold")


# ---------------------------------------------------------------- text utils

def text_w(d, txt, f):
    return d.textlength(txt, font=f)


def wrap(d, txt, f, width, max_lines=None):
    """Greedy word wrap; adds an ellipsis if truncated by max_lines."""
    words = (txt or "").split()
    lines, cur = [], ""
    for w in words:
        trial = (cur + " " + w).strip()
        if text_w(d, trial, f) <= width:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = w
            while text_w(d, cur, f) > width and len(cur) > 1:  # very long word
                cur = cur[:-1]
    if cur:
        lines.append(cur)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
        last = lines[-1]
        while last and text_w(d, last + "…", f) > width:
            last = last[:-1].rstrip()
        lines[-1] = last + "…"
    return lines


def line_h(f):
    a, b = f.getmetrics()
    return a + b


def fit(d, txt, f, width):
    if text_w(d, txt, f) <= width:
        return txt
    while txt and text_w(d, txt + "…", f) > width:
        txt = txt[:-1]
    return txt.rstrip() + "…"


def rule(d, x0, x1, y, w=1, fill=BLACK):
    d.rectangle([x0, y, x1, y + w - 1], fill=fill)


def section_head(d, x, y, width, title):
    """Small-caps style section label with a rule underneath. Returns new y."""
    f = F_LABEL(15)
    d.text((x, y), title.upper(), font=f, fill=BLACK)
    y += line_h(f) + 1
    rule(d, x, x + width, y, 2)
    return y + 6


# ---------------------------------------------------------------- weather icons

def _cloud(d, cx, cy, s, fill=WHITE, outline=BLACK, w=2):
    # three overlapping circles + flat base
    r1, r2, r3 = s * 0.22, s * 0.30, s * 0.20
    parts = [
        (cx - s * 0.22, cy + s * 0.02, r1),
        (cx + s * 0.02, cy - s * 0.08, r2),
        (cx + s * 0.26, cy + s * 0.04, r3),
    ]
    base = [cx - s * 0.22, cy + s * 0.02, cx + s * 0.26, cy + s * 0.24]
    for (x, y, r) in parts:
        d.ellipse([x - r, y - r, x + r, y + r], fill=outline)
    d.rectangle([base[0], base[1], base[2], base[3]], fill=outline)
    for (x, y, r) in parts:
        d.ellipse([x - r + w, y - r + w, x + r - w, y + r - w], fill=fill)
    d.rectangle([base[0], base[1], base[2], base[3] - w], fill=fill)


def _sun(d, cx, cy, s, rays=True):
    r = s * 0.2
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
    if rays:
        for i in range(8):
            a = i * math.pi / 4
            x0, y0 = cx + math.cos(a) * r * 1.45, cy + math.sin(a) * r * 1.45
            x1, y1 = cx + math.cos(a) * r * 2.1, cy + math.sin(a) * r * 2.1
            d.line([x0, y0, x1, y1], fill=BLACK, width=max(2, int(s / 22)))


def _moon(d, cx, cy, s):
    r = s * 0.26
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=BLACK)
    o = r * 0.55
    d.ellipse([cx - r + o, cy - r - o * 0.4, cx + r + o, cy + r - o * 0.4], fill=WHITE)


def weather_icon(d, cond, x, y, s):
    """Draw an icon for an HA weather condition in the box (x, y, s, s)."""
    cx, cy = x + s / 2, y + s / 2
    cond = (cond or "").lower()
    lw = max(2, int(s / 20))
    if cond == "sunny":
        _sun(d, cx, cy, s)
    elif cond == "clear-night":
        _moon(d, cx, cy, s)
    elif cond == "partlycloudy":
        _sun(d, cx - s * 0.14, cy - s * 0.14, s * 0.8)
        _cloud(d, cx + s * 0.06, cy + s * 0.1, s * 0.85)
    elif cond in ("cloudy", "exceptional"):
        _cloud(d, cx + s * 0.12, cy - s * 0.12, s * 0.6, fill=LIGHT)
        _cloud(d, cx - s * 0.02, cy + s * 0.06, s * 0.9)
    elif cond == "fog":
        for i in range(4):
            yy = cy - s * 0.24 + i * s * 0.16
            d.line([x + s * 0.15 + (i % 2) * s * 0.08, yy, x + s * 0.85 - ((i + 1) % 2) * s * 0.08, yy],
                   fill=BLACK, width=lw)
    elif cond in ("windy", "windy-variant"):
        for i, ln in enumerate((0.7, 0.55, 0.4)):
            yy = cy - s * 0.18 + i * s * 0.18
            x0 = x + s * 0.12
            d.line([x0, yy, x0 + s * ln, yy], fill=BLACK, width=lw)
            d.arc([x0 + s * ln - s * 0.08, yy - s * 0.16, x0 + s * ln + s * 0.08, yy], 270, 120,
                  fill=BLACK, width=lw)
    else:
        # precipitation family: cloud on top, something falling
        _cloud(d, cx, cy - s * 0.12, s * 0.9)
        top = cy + s * 0.16
        xs = [cx - s * 0.2, cx, cx + s * 0.2]
        if cond in ("rainy", "pouring", "lightning-rainy", "snowy-rainy", "hail"):
            n = 3 if cond != "pouring" else 3
            for i, xx in enumerate(xs[:n]):
                ln = s * (0.22 if cond == "pouring" else 0.14)
                d.line([xx + s * 0.05, top + s * 0.04, xx - s * 0.03, top + s * 0.04 + ln],
                       fill=BLACK, width=lw)
        if cond in ("snowy", "snowy-rainy"):
            for xx in (xs if cond == "snowy" else xs[1:2]):
                r = s * 0.05
                yy = top + s * 0.18
                d.ellipse([xx - r, yy - r, xx + r, yy + r], fill=BLACK)
        if cond == "hail":
            for xx in xs:
                r = s * 0.04
                d.ellipse([xx - r, top + s * 0.24 - r, xx + r, top + s * 0.24 + r], fill=BLACK)
        if cond in ("lightning", "lightning-rainy"):
            bx = cx + (s * 0.12 if cond == "lightning-rainy" else 0)
            pts = [(bx + s * 0.04, top - s * 0.02), (bx - s * 0.08, top + s * 0.16),
                   (bx, top + s * 0.16), (bx - s * 0.06, top + s * 0.32),
                   (bx + s * 0.1, top + s * 0.1), (bx + s * 0.02, top + s * 0.1)]
            d.polygon(pts, fill=BLACK)


CONDITION_TEXT = {
    "clear-night": "Clear", "cloudy": "Cloudy", "exceptional": "Unsettled", "fog": "Foggy",
    "hail": "Hail", "lightning": "Thunder", "lightning-rainy": "Thundery showers",
    "partlycloudy": "Partly cloudy", "pouring": "Heavy rain", "rainy": "Rain",
    "snowy": "Snow", "snowy-rainy": "Sleet", "sunny": "Sunny", "windy": "Windy",
    "windy-variant": "Windy, cloudy",
}


def ordinal(n):
    return f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


# ---------------------------------------------------------------- sections

def draw_masthead(d, data, y):
    today = data["today"]
    title = data.get("title", "The House Gazette")
    rule(d, M, W - M, y, 1)
    y += 8
    f = F_MAST(50)
    size = 50
    while text_w(d, title, f) > W - 2 * M and size > 30:
        size -= 2
        f = F_MAST(size)
    tw = text_w(d, title, f)
    d.text(((W - tw) / 2, y - 6), title, font=f, fill=BLACK)
    y += size + 4
    rule(d, M, W - M, y, 2)
    rule(d, M, W - M, y + 4, 1)
    y += 9
    fl = F_LABEL(13)
    left = f"No. {data.get('edition', 1)}"
    mid = today.strftime("%A ") + ordinal(today.day) + today.strftime(" %B %Y")
    right = data.get("motto", "Price: one cup of tea")
    d.text((M, y), left.upper(), font=fl, fill=BLACK)
    d.text(((W - text_w(d, mid.upper(), fl)) / 2, y), mid.upper(), font=fl, fill=BLACK)
    d.text((W - M - text_w(d, right.upper(), fl), y), right.upper(), font=fl, fill=BLACK)
    y += line_h(fl) + 2
    rule(d, M, W - M, y, 1)
    rule(d, M, W - M, y + 3, 2)
    return y + 12


def draw_weather(d, data, y):
    wx = data.get("weather") or {}
    top = y
    hgt = 122
    if not wx:
        d.text((M, y), "Weather unavailable this morning.", font=F_ITAL(16), fill=DARK)
        return y + 30
    # Left: today
    cond = wx.get("condition")
    weather_icon(d, cond, M, y + 4, 78)
    fb = F_BIG(58)
    hi = wx.get("high")
    temp_txt = f"{round(hi)}" if hi is not None else "–"
    d.text((M + 88, y - 12), temp_txt, font=fb, fill=BLACK)
    tw = text_w(d, temp_txt, fb)
    d.text((M + 90 + tw, y - 4), "°", font=F_HEAD(30), fill=BLACK)
    tx = M + 88
    ty = y + 62
    lo = wx.get("low")
    d.text((tx, ty), CONDITION_TEXT.get(cond, (cond or "").title()), font=F_HEAD(16), fill=BLACK)
    ty += 21
    bits = []
    if lo is not None:
        bits.append(f"Low {round(lo)}°")
    if wx.get("rain_chance") is not None:
        bits.append(f"Rain {round(wx['rain_chance'])}%")
    elif wx.get("rain_mm") is not None:
        bits.append("Dry" if wx["rain_mm"] < 0.2 else f"Rain {wx['rain_mm']:.1f} mm")
    d.text((tx, ty), "  ·  ".join(bits), font=F_BODY(14), fill=DARK)
    low_bits = []
    if wx.get("wind") is not None:
        low_bits.append(f"Wind {round(wx['wind'])} mph")
    if wx.get("sunrise") and wx.get("sunset"):
        low_bits.append(f"Sun {wx['sunrise']}–{wx['sunset']}")
    if low_bits:
        d.text((M, y + 102), "   ".join(low_bits), font=F_ITAL(13), fill=DARK)

    # Right: next days
    days = (wx.get("days") or [])[:4]
    if days:
        x0 = 330
        d.line([x0 - 14, top, x0 - 14, top + hgt - 2], fill=MID, width=1)
        colw = (W - M - x0) / len(days)
        for i, day in enumerate(days):
            cx = x0 + i * colw
            lab = day["label"].upper()
            fl = F_LABEL(14)
            d.text((cx + (colw - text_w(d, lab, fl)) / 2, top), lab, font=fl, fill=BLACK)
            weather_icon(d, day.get("condition"), cx + (colw - 40) / 2, top + 24, 40)
            hl = f"{round(day['high'])}°" if day.get("high") is not None else "–"
            ll = f"{round(day['low'])}°" if day.get("low") is not None else ""
            fh = F_HEAD(17)
            fs = F_BODY(14)
            wh, wl = text_w(d, hl, fh), text_w(d, ll, fs)
            sx = cx + (colw - (wh + 6 + wl)) / 2
            d.text((sx, top + 70), hl, font=fh, fill=BLACK)
            d.text((sx + wh + 6, top + 73), ll, font=fs, fill=MID)
            rt = None
            if day.get("rain_chance") is not None:
                rt = f"{round(day['rain_chance'])}% rain"
            elif day.get("rain_mm") is not None:
                rt = "dry" if day["rain_mm"] < 0.2 else f"{day['rain_mm']:.0f} mm rain" if day["rain_mm"] >= 1 else "drizzle"
            if rt:
                fr = F_ITAL(12)
                d.text((cx + (colw - text_w(d, rt, fr)) / 2, top + 94), rt, font=fr, fill=DARK)
    y = top + hgt
    rule(d, M, W - M, y, 1)
    return y + 10


def _event_line(e):
    t = e.get("time") or "All day"
    return t, e.get("title", "")


def draw_calendar(d, data, x, y, width, y_max):
    y = section_head(d, x, y, width, "On the Calendar")
    today_events = data.get("events_today") or []
    upcoming = data.get("events_upcoming") or []

    ftime = F_LABEL(14)
    ftitle = F_BODY(16)
    fsmall = F_ITAL(13)
    time_w = 64

    d.text((x, y), "Today", font=F_HEAD(17), fill=BLACK)
    y += 23
    if not today_events:
        d.text((x, y), "Nothing in the diary. A free day.", font=F_ITAL(15), fill=DARK)
        y += 22
    for e in today_events:
        if y + 22 > y_max:
            break
        t, title = _event_line(e)
        d.text((x, y + 2), t.upper(), font=ftime, fill=DARK)
        lines = wrap(d, title, ftitle, width - time_w, max_lines=2)
        for i, ln in enumerate(lines):
            d.text((x + time_w, y), ln, font=ftitle, fill=BLACK)
            y += 20
        if e.get("who"):
            d.text((x + time_w, y - 2), e["who"], font=fsmall, fill=MID)
            y += 16
        y += 3

    y += 4
    if y + 50 < y_max:
        d.line([x, y, x + width, y], fill=LIGHT, width=1)
        y += 6
        d.text((x, y), "Coming up", font=F_HEAD(17), fill=BLACK)
        y += 23
        if not upcoming:
            d.text((x, y), "A quiet few days ahead.", font=F_ITAL(15), fill=DARK)
            y += 22
        for grp in upcoming:
            if y + 38 > y_max:
                break
            d.text((x, y), grp["label"].upper(), font=F_LABEL(13), fill=BLACK)
            y += 18
            for e in grp["events"]:
                if y + 20 > y_max:
                    break
                t, title = _event_line(e)
                d.text((x, y + 2), t.upper(), font=ftime, fill=MID)
                d.text((x + time_w, y), fit(d, title, F_BODY(15), width - time_w), font=F_BODY(15), fill=BLACK)
                y += 19
            y += 2
    return y


def draw_house(d, data, x, y, width, y_max):
    y = section_head(d, x, y, width, "House Notes")
    notes = data.get("house") or []
    if not notes:
        d.text((x, y), "All quiet at home.", font=F_ITAL(15), fill=DARK)
        return y + 22
    for n in notes:
        if y + 20 > y_max:
            break
        label = n.get("label", "")
        val = n.get("value", "")
        flag = n.get("flag")
        if label:
            d.text((x, y), label.upper(), font=F_LABEL(13), fill=DARK)
            y += 17
        f = F_HEAD(14) if flag else F_BODY(14)
        ind = 12 if flag else 0
        lines = wrap(d, val, f, width - ind, max_lines=3)
        for i, ln in enumerate(lines):
            if y + 18 > y_max:
                break
            if flag and i == 0:
                d.polygon([(x, y + 5), (x + 7, y + 10), (x, y + 15)], fill=BLACK)
            d.text((x + ind, y), ln, font=f, fill=BLACK)
            y += 18
        y += 5
    return y


def draw_news(d, data, y, y_max):
    stories = data.get("news") or []
    y = section_head(d, M, y, W - 2 * M, data.get("news_title", "The News"))
    if not stories:
        d.text((M, y), "The newswire was silent this morning.", font=F_ITAL(15), fill=DARK)
        return y + 22
    # lead story, full width
    lead = stories[0]
    fh = F_HEAD(21)
    for ln in wrap(d, lead["title"], fh, W - 2 * M, max_lines=2):
        d.text((M, y), ln, font=fh, fill=BLACK)
        y += 25
    if lead.get("source"):
        d.text((M, y), lead["source"].upper(), font=F_LABEL(12), fill=MID)
        y += 17
    if lead.get("summary"):
        for ln in wrap(d, lead["summary"], F_BODY(14), W - 2 * M, max_lines=2):
            d.text((M, y), ln, font=F_BODY(14), fill=DARK)
            y += 18
    y += 6
    rule(d, M, W - M, y, 1, fill=MID)
    y += 8

    # remaining stories: two columns of headlines
    gap = 20
    colw = (W - 2 * M - gap) / 2
    cols = [M, M + colw + gap]
    col, cy = 0, y
    start_y = y
    fh2 = F_HEAD(14)
    for s in stories[1:]:
        tl = wrap(d, s["title"], fh2, colw - 12, max_lines=2)
        need = len(tl) * 18 + 9
        if cy + need > y_max:
            if col == 0:
                col, cy = 1, start_y
                if cy + need > y_max:
                    break
            else:
                break
        x = cols[col]
        d.rectangle([x, cy + 7, x + 4, cy + 11], fill=BLACK)
        for ln in tl:
            d.text((x + 12, cy), ln, font=fh2, fill=BLACK)
            cy += 18
        cy += 9
    d.line([M + colw + gap / 2, start_y, M + colw + gap / 2, y_max - 6], fill=LIGHT, width=1)
    return y_max


def draw_footer(d, data):
    y = H - 22
    rule(d, M, W - M, y - 4, 1)
    f = F_ITAL(12)
    left = f"Printed {data['printed'].strftime('%H:%M')} by Home Assistant"
    right = data.get("footer_right") or ""
    d.text((M, y), left, font=f, fill=DARK)
    if right:
        d.text((W - M - text_w(d, right, f), y), right, font=f, fill=DARK)


def render(data, path=None):
    img = Image.new("L", (W, H), WHITE)
    d = ImageDraw.Draw(img)
    y = M - 6
    y = draw_masthead(d, data, y)
    y = draw_weather(d, data, y)

    # Middle band: calendar (wide) | house notes (narrow)
    mid_top = y
    mid_max = data.get("_mid_max", 530)
    lw = 340
    gap = 18
    rx = M + lw + gap
    rw = W - M - rx
    yl = draw_calendar(d, data, M, mid_top, lw, mid_max)
    yr = draw_house(d, data, rx, mid_top, rw, mid_max)
    mid_bottom = min(max(yl, yr) + 4, mid_max)
    d.line([M + lw + gap / 2, mid_top, M + lw + gap / 2, mid_bottom], fill=MID, width=1)
    rule(d, M, W - M, mid_bottom + 2, 2)
    rule(d, M, W - M, mid_bottom + 6, 1)

    draw_news(d, data, mid_bottom + 14, H - 30)
    draw_footer(d, data)

    # Kindle 4 shows 16 grey levels: quantise so nothing is lost to dithering
    img = img.point(lambda v: (v // 17) * 17)
    if path:
        img.save(path, "PNG", optimize=True)
    return img
