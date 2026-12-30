#!/usr/bin/python3
"""Tests for kiosk usage stats: counting sessions in kiosk-sessiond, the on/off switch from the
manager (kiosk-config, kiosk-checkin), and what kiosk-checkin sends.
Run: python3 -I tests/kiosk_usage_test.py
Kiosk usage stats 2026_12_14 -Aria (Via Claude)"""
import datetime as dt
import email.utils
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
sd.CLOCK_OK = os.path.join(R, "clock-ok")
open(sd.CLOCK_OK, "w").close()      # the clock checks are tested at the end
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
    check("manager stats %r -> sessions %s" % (stats, parsed and parsed["stats"]), not problems and ("sessions" in parsed["stats"]) is want)
odd, problems = cfg.validate(ci.to_toml(base).replace("sessions = false", 'sessions = "true"'))
check("a group file with an odd value is still used, stats off", not problems and odd["stats"] == [])
check("group files without [stats] are fine", cfg.validate('home_pages = ["https://a.com"]\n[allow]\nsites = ["a.com"]\n')[0]["stats"] == [])
every = dict(base, stats={k: True for k in cfg.STATS_KINDS})
check("all seven kinds reach kiosk-config", cfg.validate(ci.to_toml(every))[0]["stats"] == sorted(cfg.STATS_KINDS))

# --- The daily report only once a day ---
ci.USAGE_SENT = os.path.join(R, "usage-sent")
check("report due when never sent", ci.usage_due())
ci.TEST = False
ci.usage_sent()
check("not due again within a day", not ci.usage_due())

# --- The other kinds: power, browser, network, admin, stick, hardware (once a minute) ---
def settings_kinds(kinds):
    with open(sd.SETTINGS, "w") as f:
        f.write("IDLE_MINUTES=6\n" + "".join("STATS_%s=%s\n" % (k.upper(), "1" if k in kinds else "0") for k in sd.FIELDS))
    os.utime(sd.SETTINGS, (0, time_counter()))


sd.write_usage({})
sd.EVENTS = os.path.join(R, "events"); sd.BROWSER_EXITS = os.path.join(R, "browser-exits"); sd.BROWSER_ENDING = os.path.join(R, "ending")
net = [True]
sd.online = lambda: net[0]
sd.wifi_signal = lambda: 60
sd.temperature = lambda: 71
sd.memory_used = lambda: 48
sd.stick_space = lambda: (5200, 7400)
sd.uptime = lambda: 120.0
settings_kinds({"power", "browser", "network", "admin", "stick", "hardware"})
h = sd.Session(360)
wall = dt.datetime(2026, 12, 15, 14, 0, tzinfo=dt.timezone.utc).timestamp() - (clock[0] - 10000.0)   # 8 am Central
for minute in range(10):
    clock[0] += 60
    if minute == 3:
        net[0] = False
    if minute == 6:
        net[0] = True
    if minute == 4:
        open(sd.EVENTS, "a").write("admin-fail\nadmin-ok\n")
        open(sd.BROWSER_EXITS, "a").write("139\n")
    h.check_idle()
day = json.load(open(sd.USAGE))["days"]["2026-12-15"]
check("power: minutes on, first/last minute, one start-up, not at night: %s" % {k: day.get(k) for k in "mftrn"},
      day["m"] == 10 and day["f"] == 8 * 60 + 1 and day["t"] == 8 * 60 + 10 and day["r"] == 1 and "n" not in day)
check("network: one drop, 3 minutes down, signal -60 dBm", day["wd"] == 1 and day["wm"] == 3 and day["wa"] == 60 and day["wn"] == 10)
check("admin: one login, one wrong password", day["ao"] == 1 and day["af"] == 1)
check("browser: one close on its own", day["c"] == 1)
check("stick: free and total space, read once a day", day["sf"] == 5200 and day["sz"] == 7400)
check("hardware: peak temperature and memory", day["tp"] == 71 and day["mp"] == 48)
check("no session fields when sessions are off", "s" not in day)
# Switching some kinds off deletes only their numbers
settings_kinds({"power", "stick"})
h.check_idle()
day = json.load(open(sd.USAGE))["days"]["2026-12-15"]
check("switched off: their fields are gone, the rest stay: %s" % sorted(day), set(day) <= {"m", "f", "t", "r", "n", "sf", "sz"} and "m" in day)
check("check-in sends them while any kind is on", ci.usage() is not None)
# Ending a session on purpose leaves a note so the browser close isn't counted
sd.subprocess = type("FakeSubprocess", (), {"run": staticmethod(lambda *a, **k: type("R", (), {"returncode": 0})())})
h.end("button")
check("End session leaves the on-purpose note for kiosk-browser", os.path.exists(sd.BROWSER_ENDING))

# --- The clock. Kiosk clock fix 2026_12_29 -Aria (Via Claude) ---
# Numbers saved before the fix (no version mark) are dropped; current ones are kept
with open(sd.USAGE, "w") as f:
    json.dump({"days": {"2026-12-01": {"m": 600}}}, f)
check("old numbers (recorded with a wrong clock) are cleared", sd.read_usage() == {})
check("check-in doesn't send old numbers", ci.usage() is None or ci.usage() == {"days": []})
sd.write_usage({"2026-12-02": {"m": 60}})
check("new numbers are kept", sd.read_usage() == {"2026-12-02": {"m": 60}})
# Until the clock is checked (and the PC has been up less than 15 minutes), nothing is counted
os.remove(sd.CLOCK_OK)
sd.uptime = lambda: 300.0
check("clock not checked yet: not trusted", not sd.clock_ok())
sd.uptime = lambda: 1000.0
check("after 15 minutes without the manager: trusted", sd.clock_ok())
open(sd.CLOCK_OK, "w").close()
# kiosk-checkin sets the clock from the manager's Date header only when it is off and believable
ran = []
ci.run = lambda *cmd: ran.append(cmd) or 0
ci.time.time = lambda: 1798000000.0                                     # 2026-12-23
ci.check_clock(email.utils.formatdate(1798000000.0 + 6 * 3600, usegmt=True))   # kiosk clock 6 hours behind
check("clock 6 hours off: set to the manager's time: %s" % ran, ran and ran[-1][:3] == ("date", "-u", "-s"))
ran.clear()
ci.check_clock(email.utils.formatdate(1798000030.0, usegmt=True))
check("clock 30 seconds off: left alone", ran == [])
for bad in (None, "", "yesterday", "Thu, 01 Jan 1970 00:00:00 GMT"):
    ci.check_clock(bad)
check("missing or unbelievable manager time: ignored", ran == [])
ci.check_clock(None, 1798000000 - 3 * 3600)
check("the manager's server_time is used first", ran and ran[-1][3] == "@%d" % (1798000000 - 3 * 3600))
ran.clear()
ci.check_clock(None, 5)
check("an unbelievable server_time is ignored", ran == [])

print("\n%s" % ("all passed" if not failed else "%d failed" % failed))
sys.exit(1 if failed else 0)
