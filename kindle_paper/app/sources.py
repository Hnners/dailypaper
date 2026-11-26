"""Collect everything the newspaper needs from Home Assistant and RSS feeds."""
import html
import logging
import os
import re
from datetime import date, datetime, timedelta, time
from zoneinfo import ZoneInfo

import feedparser
import requests

log = logging.getLogger("kindle_paper")

HA_URL = os.environ.get("HA_URL", "http://supervisor/core/api")
def _token():
    for key in ("HA_TOKEN", "SUPERVISOR_TOKEN", "HASSIO_TOKEN"):
        if os.environ.get(key):
            return os.environ[key]
        # s6-overlay keeps the container environment here when it isn't passed on
        try:
            with open(f"/run/s6/container_environment/{key}") as f:
                v = f.read().strip()
                if v:
                    return v
        except OSError:
            pass
    return ""


HA_TOKEN = _token()


class HA:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers["Authorization"] = f"Bearer {HA_TOKEN}"
        self.s.headers["Content-Type"] = "application/json"

    def get(self, path, **params):
        r = self.s.get(f"{HA_URL}{path}", params=params, timeout=20)
        r.raise_for_status()
        return r.json()

    def post(self, path, payload):
        r = self.s.post(f"{HA_URL}{path}", json=payload, timeout=30)
        r.raise_for_status()
        return r.json() if r.content else None

    def service_response(self, domain, service, payload):
        r = self.s.post(f"{HA_URL}/services/{domain}/{service}?return_response", json=payload, timeout=30)
        r.raise_for_status()
        return r.json().get("service_response", {})

    def state(self, entity_id):
        try:
            return self.get(f"/states/{entity_id}")
        except Exception:
            return None


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _fmt_time(dt):
    return dt.strftime("%H:%M")


# ------------------------------------------------------------------ calendar

def _parse_event_time(val, tz):
    """HA returns {'dateTime': ...} or {'date': ...}."""
    if isinstance(val, dict):
        if "dateTime" in val:
            return datetime.fromisoformat(val["dateTime"]).astimezone(tz), False
        if "date" in val:
            return datetime.combine(date.fromisoformat(val["date"]), time(0), tz), True
    if isinstance(val, str):
        if len(val) == 10:
            return datetime.combine(date.fromisoformat(val), time(0), tz), True
        return datetime.fromisoformat(val).astimezone(tz), False
    return None, False


def get_calendar(ha, opts, tz, today):
    wanted = opts.get("calendars") or []
    exclude = set(opts.get("exclude_calendars") or [])
    if not wanted:
        try:
            wanted = [c["entity_id"] for c in ha.get("/calendars")]
        except Exception as e:
            log.warning("Could not list calendars: %s", e)
            wanted = []
    wanted = [c for c in wanted if c not in exclude]
    labels = {c.get("entity"): c.get("label", "") for c in (opts.get("calendar_labels") or [])}

    days_ahead = int(opts.get("days_ahead", 4))
    start = datetime.combine(today, time(0), tz)
    end = start + timedelta(days=days_ahead + 1)
    events = []
    for cal in wanted:
        try:
            raw = ha.get(f"/calendars/{cal}", start=start.isoformat(), end=end.isoformat())
        except Exception as e:
            log.warning("Calendar %s failed: %s", cal, e)
            continue
        for ev in raw:
            st, all_day = _parse_event_time(ev.get("start"), tz)
            en, _ = _parse_event_time(ev.get("end"), tz)
            if not st:
                continue
            events.append({
                "start": st, "end": en, "all_day": all_day,
                "title": ev.get("summary") or "(untitled)",
                "who": labels.get(cal, ""),
            })

    events.sort(key=lambda e: (e["start"].date(), not e["all_day"], e["start"]))
    seen = set()
    today_list, by_day = [], {}
    for e in events:
        key = (e["title"], e["start"])
        if key in seen:
            continue
        seen.add(key)
        # multi-day all-day events show on every day they cover
        first = e["start"].date()
        last = (e["end"] - timedelta(seconds=1)).date() if e["end"] else first
        dd = max(first, today)
        while dd <= last and dd <= today + timedelta(days=days_ahead):
            item = {"time": None if e["all_day"] else _fmt_time(e["start"]),
                    "title": e["title"], "who": e["who"]}
            if not e["all_day"] and dd != first:
                item["time"] = "cont."
            if dd == today:
                today_list.append(item)
            else:
                by_day.setdefault(dd, []).append(item)
            if not e["all_day"]:
                break
            dd += timedelta(days=1)

    upcoming = []
    for dd in sorted(by_day):
        if (dd - today).days == 1:
            lab = "Tomorrow"
        else:
            lab = dd.strftime("%A %-d")
        upcoming.append({"label": lab, "events": by_day[dd]})
    return today_list, upcoming


# ------------------------------------------------------------------ weather

def get_weather(ha, opts, tz, today):
    eid = opts.get("weather_entity", "weather.forecast_home")
    st = ha.state(eid)
    if not st:
        return None
    attrs = st.get("attributes", {})
    unit = attrs.get("wind_speed_unit", "km/h")
    try:
        resp = ha.service_response("weather", "get_forecasts", {"entity_id": eid, "type": "daily"})
        fc = resp.get(eid, {}).get("forecast", [])
    except Exception as e:
        log.warning("Forecast failed: %s", e)
        fc = []

    def wind_mph(v):
        v = _num(v)
        if v is None:
            return None
        return v / 1.609 if unit == "km/h" else (v * 2.237 if unit == "m/s" else v)

    days = []
    for f in fc:
        dt = datetime.fromisoformat(f["datetime"]).astimezone(tz)
        days.append({
            "date": dt.date(), "condition": f.get("condition"),
            "high": _num(f.get("temperature")), "low": _num(f.get("templow")),
            "rain_chance": _num(f.get("precipitation_probability")),
            "rain_mm": _num(f.get("precipitation")),
            "wind": wind_mph(f.get("wind_speed")),
        })
    today_fc = next((x for x in days if x["date"] == today), None)
    rest = [x for x in days if x["date"] > today][:4]
    for x in rest:
        x["label"] = x["date"].strftime("%a")

    out = {
        "condition": (today_fc or {}).get("condition") or st.get("state"),
        "high": (today_fc or {}).get("high", _num(attrs.get("temperature"))),
        "low": (today_fc or {}).get("low"),
        "rain_chance": (today_fc or {}).get("rain_chance"),
        "rain_mm": (today_fc or {}).get("rain_mm"),
        "wind": (today_fc or {}).get("wind") or wind_mph(attrs.get("wind_speed")),
        "days": rest,
    }
    sun = ha.state("sun.sun")
    if sun:
        a = sun.get("attributes", {})
        try:
            rise = datetime.fromisoformat(a["next_rising"]).astimezone(tz)
            sset = datetime.fromisoformat(a["next_setting"]).astimezone(tz)
            out["sunrise"], out["sunset"] = _fmt_time(rise), _fmt_time(sset)
        except Exception:
            pass
    return out


# ------------------------------------------------------------------ house notes

def _yesterday_max(ha, entity_ids, tz, today):
    """Max value each 'today' counter reached yesterday (i.e. yesterday's total)."""
    start = datetime.combine(today - timedelta(days=1), time(0), tz)
    end = datetime.combine(today, time(0), tz)
    out = {}
    try:
        data = ha.get(f"/history/period/{start.isoformat()}",
                      end_time=end.isoformat(),
                      filter_entity_id=",".join(entity_ids),
                      minimal_response="", no_attributes="")
    except Exception as e:
        log.warning("History failed: %s", e)
        return out
    for series in data:
        if not series:
            continue
        eid = series[0].get("entity_id")
        vals = [_num(p.get("state")) for p in series]
        vals = [v for v in vals if v is not None]
        if eid and vals:
            out[eid] = max(vals)
    return out


def get_house(ha, opts, tz, today):
    h = opts.get("house") or {}
    notes = []

    # --- energy yesterday
    solar = h.get("solar_today")
    load = h.get("home_load_today")
    imp = h.get("grid_import_today")
    exp = h.get("grid_export_today")
    ids = [e for e in (solar, load, imp, exp) if e]
    if ids:
        y = _yesterday_max(ha, ids, tz, today)
        parts = []
        if solar in y:
            parts.append(f"Solar {y[solar]:.1f}")
        if load in y:
            parts.append(f"used {y[load]:.1f}")
        if imp in y:
            parts.append(f"grid {y[imp]:.1f}")
        if exp in y and y[exp] >= 0.1:
            parts.append(f"export {y[exp]:.1f}")
        if parts:
            notes.append({"label": "Energy yesterday", "value": " · ".join(parts) + " kWh"})

    # --- home battery
    if h.get("home_battery_soc"):
        s = ha.state(h["home_battery_soc"])
        v = _num(s and s.get("state"))
        if v is not None:
            notes.append({"label": "Home battery", "value": f"{v:.0f}% charged."})

    # --- car
    if h.get("car_battery"):
        s = ha.state(h["car_battery"])
        v = _num(s and s.get("state"))
        if v is not None:
            txt = f"{h.get('car_name', 'Car')}: {v:.0f}%"
            if h.get("car_range"):
                r = ha.state(h["car_range"])
                rv = _num(r and r.get("state"))
                if rv is not None:
                    unit = (r.get("attributes") or {}).get("unit_of_measurement", "mi")
                    txt += f", {rv:.0f} {unit} range"
            if h.get("car_plugged_in"):
                p = ha.state(h["car_plugged_in"])
                if p and p.get("state") == "on":
                    txt += ", plugged in"
            notes.append({"label": "On the drive", "value": txt + ".",
                          "flag": v < float(h.get("car_low_percent", 30))})

    # --- M.A.S.H. maintenance (days-until sensors)
    prefix = h.get("maintenance_prefix", "sensor.mash_")
    if prefix:
        window = int(h.get("maintenance_window_days", 30))
        skip = set(h.get("maintenance_exclude") or []) | {"sensor.mash_due_soon"}
        try:
            states = ha.get("/states")
        except Exception:
            states = []
        due = []
        for s in states:
            eid = s["entity_id"]
            if not eid.startswith(prefix) or eid in skip:
                continue
            v = _num(s.get("state"))
            if v is None or v > window:
                continue
            due.append((v, s["attributes"].get("friendly_name", eid)))
        due.sort()
        for i, (v, name) in enumerate(due[:4]):
            v = int(v)
            if v < 0:
                when = f"overdue by {-v} day{'s' if v != -1 else ''}"
            elif v == 0:
                when = "due today"
            else:
                when = f"due in {v} day{'s' if v != 1 else ''}"
            notes.append({"label": "Jobs due" if i == 0 else "",
                          "value": f"{name}: {when}.", "flag": True})

    # --- shopping list
    if h.get("shopping_list"):
        try:
            r = ha.service_response("todo", "get_items",
                                    {"entity_id": h["shopping_list"], "status": "needs_action"})
            items = r.get(h["shopping_list"], {}).get("items", [])
            if items:
                names = [i["summary"] for i in items]
                shown = ", ".join(names[:5]) + (f" and {len(names) - 5} more" if len(names) > 5 else "")
                notes.append({"label": f"Shopping list ({len(names)})", "value": shown + "."})
        except Exception as e:
            log.warning("Shopping list failed: %s", e)

    # --- free-form extra lines: {label, entity, template} where template uses {state}
    for extra in h.get("extra") or []:
        s = ha.state(extra.get("entity", ""))
        if not s or s.get("state") in ("unknown", "unavailable"):
            continue
        unit = (s.get("attributes") or {}).get("unit_of_measurement", "")
        try:
            val = extra.get("template", "{state}{unit}").format(state=s["state"], unit=unit)
        except Exception:
            val = s["state"]
        notes.append({"label": extra.get("label", ""), "value": val})
    return notes


# ------------------------------------------------------------------ news

TAG_RE = re.compile(r"<[^>]+>")


def clean(t):
    return re.sub(r"\s+", " ", html.unescape(TAG_RE.sub("", t or ""))).strip()


def get_news(opts):
    feeds = opts.get("news_feeds") or []
    per = int(opts.get("stories_per_feed", 4))
    total = int(opts.get("max_stories", 9))
    buckets = []
    for f in feeds:
        url = f.get("url") if isinstance(f, dict) else f
        name = f.get("name", "") if isinstance(f, dict) else ""
        try:
            r = requests.get(url, timeout=20, headers={"User-Agent": "KindlePaper/1.0"})
            parsed = feedparser.parse(r.content)
        except Exception as e:
            log.warning("Feed %s failed: %s", url, e)
            continue
        items = []
        seen = set()
        for e in parsed.entries:
            title = clean(e.get("title"))
            if not title or title.lower() in seen:
                continue
            seen.add(title.lower())
            items.append({"title": title, "summary": clean(e.get("summary", ""))[:300],
                          "source": name or clean(parsed.feed.get("title", ""))})
            if len(items) >= per:
                break
        buckets.append(items)
    # interleave feeds so the lead is from the first feed and local news isn't buried
    out = []
    i = 0
    while len(out) < total and any(i < len(b) for b in buckets):
        for b in buckets:
            if i < len(b) and len(out) < total:
                out.append(b[i])
        i += 1
    return out


# ------------------------------------------------------------------ assemble

def collect(opts, state):
    ha = HA()
    try:
        tzname = ha.get("/config").get("time_zone", "Europe/London")
    except Exception:
        tzname = "Europe/London"
    tz = ZoneInfo(tzname)
    now = datetime.now(tz)
    today = now.date()

    data = {"today": today, "printed": now, "title": opts.get("title"),
            "motto": opts.get("motto"), "news_title": opts.get("news_title", "The News")}
    first = date.fromisoformat(state.setdefault("first_edition", today.isoformat()))
    data["edition"] = (today - first).days + 1

    for key, fn in (("weather", lambda: get_weather(ha, opts, tz, today)),
                    ("house", lambda: get_house(ha, opts, tz, today)),
                    ("news", lambda: get_news(opts))):
        try:
            data[key] = fn()
        except Exception as e:
            log.exception("%s failed: %s", key, e)
            data[key] = None
    try:
        data["events_today"], data["events_upcoming"] = get_calendar(ha, opts, tz, today)
    except Exception as e:
        log.exception("calendar failed: %s", e)
        data["events_today"], data["events_upcoming"] = [], []

    bat = state.get("kindle_battery")
    if bat is not None:
        data["footer_right"] = f"Kindle battery {bat}%"
    return data
