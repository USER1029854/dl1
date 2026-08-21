import sys, os as _os; sys.path.insert(0, _os.path.dirname(_os.path.dirname(_os.path.abspath(__file__))))
"""Worked example: the event -> promotion path.

Everything here is REAL — Lido's live buffered value, its Immunefi ceiling, its
prior-art — EXCEPT one seeded fact: we set the monitor's *previous* snapshot for
the stETH proxy to a synthetic prior implementation, representing "an upgrade
landed since the last monitor cycle." This is how the standing monitor promotes:
it fires freshness on the impl change, and the fresh window collapses the
duplicate-risk term (nobody has reviewed code that landed hours ago), so a
watched-but-static $26M target that was NOT worth auditing becomes strongly
positive-EV the moment it upgrades. Run: python examples/worked_freshness.py
"""
import time, json, glob, os
from datetime import datetime, timezone
import yaml
from targetsel.reader import ChainReader
from targetsel.prices import Prices
from targetsel import pipeline
from targetsel.economic_gate import load_programs

now_ts = int(time.time())
ts_iso = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
reader = ChainReader(); prices = Prices(reader.es)
wl = yaml.safe_load(open("watchlist/watchlist.yaml"))
prior_art = {json.load(open(f))["protocol"]: json.load(open(f)) for f in glob.glob("data/prior_art/*.json")}
ctx = {"programs": load_programs("data/programs.json"),
       "known_good": json.load(open("data/known_good_hashes.json"))["entries"],
       "prior_art": prior_art, "ts_iso": ts_iso, "fresh_window_days": 30.0, "min_ev": 0.0,
       # SEEDED: prior monitor snapshot shows a different (older) impl for stETH
       "prev_snapshot": {"1:0xae7ab96520de3a18e5e111b5eaab095312d7fe84":
                         "0x000000000000000000000000000000000000dead"}}
lido = next(p for p in wl["protocols"] if p["name"] == "lido")
res = pipeline.assess_protocol(reader, prices, lido, ctx, now_ts)
if res["promote"]:
    md = res["dossier"].to_markdown()
    print(md)
    os.makedirs("examples/output", exist_ok=True)
    banner = ("<!-- SEEDED EVENT: the stETH prior impl is synthetic (0x…dead) to represent an\n"
              "     upgrade detected since the last monitor cycle. All other numbers are live. -->\n\n")
    open("examples/output/freshness_promotion_lido.md", "w").write(banner + md)
    print("\n[written to examples/output/freshness_promotion_lido.md]")
else:
    print("NOT promoted:", res["reason"])
