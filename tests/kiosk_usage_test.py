#!/usr/bin/python3
"""Tests for kiosk usage stats: counting sessions in kiosk-sessiond, the on/off switch from the
manager (kiosk-config, kiosk-checkin), and what kiosk-checkin sends.
Run: python3 -I tests/kiosk_usage_test.py
Kiosk usage stats 2026_12_14 -Aria (Via Claude)"""
import datetime as dt
import importlib.machinery
import importlib.util
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
AGENT = os.path.join(HERE, "..", "agent")
R = tempfile.mkdtemp(prefix="kiosk-usage-test-")
os.environ["KIOSK_ETC"] = R
os.environ["KIOSK_TEST"] = "1"


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), os.path.join(AGENT, name))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


sd = load("kiosk-sessiond")
cfg = load("kiosk-config")
ci = load("kiosk-checkin")

sd.USAGE = os.path.join(R, "usage.json")
sd.SETTINGS = os.path.join(R, "settings")
saves = []
sd.save_to_stick = lambda: saves.append(1)
sd.is_active = lambda unit: False
sd.kiosk_on_screen = lambda: True
sd.subprocess = type("FakeSubprocess", (), {"run": staticmethod(lambda *a, **k: type("R", (), {"returncode": 1})())})   # no pkill / systemctl
failed = 0


def check(name, ok):
    global failed
    print(("PASS  " if ok else "FAIL  ") + name)
    failed += not ok


# --- US Central days and hours, with and without the system's time zone data ---
for when, want in ((dt.datetime(2026, 12, 14, 15, 30, tzinfo=dt.timezone.utc), ("2026-12-14", 9)),   # CST, UTC-6
                   (dt.datetime(2026, 7, 1, 3, 10, tzinfo=dt.timezone.utc), ("2026-06-30", 22)),     # CDT, UTC-5
                   (dt.datetime(2026, 3, 8, 7, 59, tzinfo=dt.timezone.utc), ("2026-03-08", 1)),      # just before DST
                   (dt.datetime(2026, 3, 8, 8, 0, tzinfo=dt.timezone.utc), ("2026-03-08", 3))):      # DST starts
    t = when.timestamp()
    saved = sd.CENTRAL
    got = sd.central(t)
    sd.CENTRAL = None
    fallback = sd.central(t)
    sd.CENTRAL = saved
    check("Central time for %s: %s (rule without tz data: %s)" % (when, got, fallback), got == want and fallback == want)


def settings(stats):
    with open(sd.SETTINGS, "w") as f:
        f.write("IDLE_MINUTES=6\nSTATS_SESSIONS=%s\n" % ("1" if stats else "0"))
    os.utime(sd.SETTINGS, (0, time_counter()))


_n = [1000]


def time_counter():
    _n[0] += 1
    return _n[0]


clock = [10000.0]
sd.time.monotonic = lambda: clock[0]
wall = dt.datetime(2026, 12, 14, 16, 0, tzinfo=dt.timezone.utc).timestamp()   # 10 am Central
sd.time.time = lambda: wall + clock[0] - 10000.0

# --- Off: nothing is counted ---
settings(False)
s = sd.Session(360)
s.check_idle()
s.touch(); clock[0] += 120; s.touch(); s.end("button")
check("stats off: no usage file", not os.path.exists(sd.USAGE))

# --- On: a 5-minute session ended with the button, a brief touch, an idle wipe ---
settings(True)
s.check_idle()
s.touch(); clock[0] += 300; s.touch(); s.end("button")
clock[0] += 50
s.touch(); clock[0] += 4; s.touch(); clock[0] += 400; s.check_idle()        # bump, then idle wipe after 6 min
clock[0] += 3600
s.touch(); clock[0] += 1200; s.touch(); clock[0] += 361; s.check_idle()      # 20 minutes, then walked away
day = json.load(open(sd.USAGE))["days"]["2026-12-14"]
check("sessions and brief touches: %s" % day, day["s"] == 2 and day["b"] == 1)
check("length leaves out the idle wait: %d s" % day["a"], day["a"] == 1500)
check("how they ended (button, idle, restart): %s" % day["e"], day["e"] == [1, 1, 0])
check("busy hours: 10 am and 11 am", day["h"][10] == 1 and day["h"][11] == 1 and sum(day["h"]) == 2)
check("length buckets: one 5-15 min, one 15-30 min", day["l"] == [0, 0, 1, 1, 0])

# --- The admin menu isn't a visitor's session ---
s.touch(); clock[0] += 30
s.close_stats(None); s.admin = True
s.touch(); clock[0] += 60; s.touch()
sd.kiosk_on_screen = lambda: False; s.check_idle(); sd.kiosk_on_screen = lambda: True
s.check_idle()                                    # back on the kiosk screen: fresh start
check("admin use not counted", json.load(open(sd.USAGE))["days"]["2026-12-14"]["s"] == 2 and s.started is None and not s.admin)

# --- Saved to the stick at most every 2 hours, and at shutdown ---
saves.clear(); s.unsaved = True; s.saved_at = clock[0]
s.keep_stats(); n1 = len(saves)
s.keep_stats(force=True); n2 = len(saves)
check("stick save waits, then saves at shutdown", n1 == 0 and n2 == 1)

# --- Only the last 31 days are kept ---
days = {"2026-10-%02d" % i: {"s": 1} for i in range(1, 32)}
days.update(json.load(open(sd.USAGE))["days"])
sd.write_usage(days)
kept = json.load(open(sd.USAGE))["days"]
check("31 days kept, newest last", len(kept) == 31 and max(kept) == "2026-12-14" and "2026-10-01" not in kept)

# --- kiosk-checkin sends the days as a list, only with stats on ---
ci.USAGE_FILE = sd.USAGE
u = ci.usage()
check("check-in sends %d days, oldest first" % len(u["days"]), len(u["days"]) == 31 and u["days"][-1]["d"] == "2026-12-14" and u["days"][-1]["s"] == 2)

# --- Switched off in the manager: the kiosk forgets its stats ---
settings(False)
s.check_idle()
check("switched off: stats cleared", json.load(open(sd.USAGE))["days"] == {} and ci.usage() is None)

# --- The switch from the manager, through kiosk-checkin and kiosk-config ---
base = {"home_pages": ["https://www.regalstaffing.com/portal"], "new_tab_page": "https://www.regalstaffing.com/portal",
        "sites": ["indeed.com"], "idle_minutes": 6, "printing": False}
for stats, want in (({"sessions": True}, True), ({"sessions": "yes"}, False), (None, False), ({}, False)):
    text = ci.to_toml(dict(base, stats=stats) if stats is not None else base)
    parsed, problems = cfg.validate(text)
    check("manager stats %r -> sessions %s" % (stats, parsed and parsed["stats_sessions"]), not problems and parsed["stats_sessions"] is want)
odd, problems = cfg.validate(ci.to_toml(base).replace("sessions = false", 'sessions = "true"'))
check("a group file with an odd value is still used, stats off", not problems and odd["stats_sessions"] is False)
check("group files without [stats] are fine", cfg.validate('home_pages = ["https://a.com"]\n[allow]\nsites = ["a.com"]\n')[0]["stats_sessions"] is False)

# --- The daily report only once a day ---
ci.USAGE_SENT = os.path.join(R, "usage-sent")
check("report due when never sent", ci.usage_due())
ci.TEST = False
ci.usage_sent()
check("not due again within a day", not ci.usage_due())

print("\n%s" % ("all passed" if not failed else "%d failed" % failed))
sys.exit(1 if failed else 0)
