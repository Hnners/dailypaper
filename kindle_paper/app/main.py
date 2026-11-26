"""Kindle Paper: builds a daily house newspaper PNG and serves it to a Kindle."""
import json
import logging
import os
import threading
import time
from datetime import datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

import render
import sources

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("kindle_paper")

DATA = os.environ.get("DATA_DIR", "/data")
OPTIONS = os.path.join(DATA, "options.json")
STATE = os.path.join(DATA, "state.json")
PNG = os.path.join(DATA, "kindle.png")
PORT = int(os.environ.get("PORT", "8099"))

lock = threading.Lock()


def load(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def save_state(state):
    with open(STATE, "w") as f:
        json.dump(state, f)


def generate():
    with lock:
        opts = load(OPTIONS, {})
        state = load(STATE, {})
        log.info("Building today's edition…")
        data = sources.collect(opts, state)
        render.render(data, PNG + ".tmp")
        os.replace(PNG + ".tmp", PNG)
        state["last_built"] = datetime.now().isoformat(timespec="seconds")
        save_state(state)
        log.info("Edition %s printed.", data.get("edition"))


def push_battery(level):
    """Expose the Kindle's battery to HA as sensor.kindle_paper_battery."""
    try:
        sources.HA().post("/states/sensor.kindle_paper_battery", {
            "state": level,
            "attributes": {"unit_of_measurement": "%", "device_class": "battery",
                           "friendly_name": "Kindle Paper battery",
                           "last_fetch": datetime.now().isoformat(timespec="seconds")},
        })
    except Exception as e:
        log.warning("Could not update battery sensor: %s", e)


def scheduler():
    while True:
        opts = load(OPTIONS, {})
        tz = ZoneInfo(os.environ.get("TZ") or "Europe/London")
        times = opts.get("edition_times") or ["05:30"]
        now = datetime.now(tz)
        upcoming = []
        for t in times:
            hh, mm = (int(x) for x in t.split(":"))
            cand = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
            if cand <= now:
                cand += timedelta(days=1)
            upcoming.append(cand)
        nxt = min(upcoming)
        log.info("Next edition at %s", nxt.strftime("%a %H:%M"))
        time.sleep(max(5, (nxt - datetime.now(tz)).total_seconds()))
        try:
            generate()
        except Exception:
            log.exception("Edition failed")


PREVIEW = """<!doctype html><html><head><meta charset=utf-8><title>Kindle Paper</title>
<style>body{{font-family:system-ui;background:#ddd;margin:2em;text-align:center}}
img{{border:14px solid #333;border-radius:10px;background:#fff;box-shadow:0 4px 20px #0005}}
a{{display:inline-block;margin:1em;padding:.6em 1.2em;background:#333;color:#fff;border-radius:6px;text-decoration:none}}</style>
</head><body><img src="kindle.png?preview={ts}" width=600 height=800><br>
<a href="generate">Print a fresh edition now</a><p>Last built: {built}</p></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        log.debug(fmt, *args)

    def _send(self, code, body, ctype):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlparse(self.path)
        path = u.path.rstrip("/").split("/")[-1]  # works behind ingress prefixes too
        q = parse_qs(u.query)
        if path == "kindle.png":
            if "battery" in q and q["battery"][0].isdigit():
                st = load(STATE, {})
                st["kindle_battery"] = int(q["battery"][0])
                save_state(st)
                threading.Thread(target=push_battery, args=(int(q["battery"][0]),), daemon=True).start()
            if not os.path.exists(PNG):
                generate()
            with open(PNG, "rb") as f:
                self._send(200, f.read(), "image/png")
        elif path == "generate":
            try:
                generate()
            except Exception as e:
                log.exception("Manual edition failed")
                return self._send(500, f"Failed: {e}".encode(), "text/plain")
            self.send_response(303)
            self.send_header("Location", "./")
            self.end_headers()
        elif path in ("", "index.html"):
            st = load(STATE, {})
            body = PREVIEW.format(ts=int(time.time()), built=st.get("last_built", "never")).encode()
            self._send(200, body, "text/html; charset=utf-8")
        else:
            self._send(404, b"not found", "text/plain")


if __name__ == "__main__":
    try:
        generate()
    except Exception:
        log.exception("First edition failed; will retry on schedule")
    threading.Thread(target=scheduler, daemon=True).start()
    log.info("Serving on port %s", PORT)
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
