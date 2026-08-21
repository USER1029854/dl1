"""targetsel CLI.

Read-only throughout. Keys come from the environment (ETHERSCAN_API_KEY,
BLOCKSCOUT_API_KEY); they are never read from disk or written anywhere.

  python -m targetsel queue                 # rank the whole watchlist into a queue
  python -m targetsel dossier <protocol>    # full dossier for one protocol
  python -m targetsel gate <protocol>       # just the economic gate (four numbers)
  python -m targetsel drift <protocol>      # just the config-drift selector
  python -m targetsel snapshot              # take a monitor impl snapshot
  python -m targetsel diff                  # diff a new snapshot vs the saved one
  python -m targetsel dormant               # check the dormant-path register live
  python -m targetsel rates                 # selector base-rates from the log
  python -m targetsel selftest              # offline unit checks (no network)
"""
from __future__ import annotations
import argparse
import glob
import json
import os
import sys
import time
from datetime import datetime, timezone

import yaml

from .config import Config
from .reader import ChainReader
from .prices import Prices
from . import pipeline, monitor, instrument, chains
from .economic_gate import load_programs, apply_gate, find_program
from .selectors import config_drift


def _now():
    t = time.time()
    return int(t), datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _load_ctx(args) -> dict:
    programs = load_programs(args.programs)
    known_good = json.load(open(args.known_good)).get("entries", [])
    prior_art = {}
    for f in glob.glob("data/prior_art/*.json"):
        d = json.load(open(f))
        prior_art[d.get("protocol", os.path.basename(f)[:-5])] = d
    wl = yaml.safe_load(open(args.watchlist))
    return {"programs": programs, "known_good": known_good, "prior_art": prior_art,
            "watchlist": wl, "fresh_window_days": args.fresh_window,
            "min_ev": getattr(args, "min_ev", 0.0)}


def _reader_prices():
    cfg = Config.from_env()
    cfg.require_etherscan()
    reader = ChainReader()
    return reader, Prices(reader.es)


def _find_prot(wl, name):
    for p in wl["protocols"]:
        if p["name"] == name:
            return p
    raise SystemExit(f"protocol {name!r} not in watchlist. Have: "
                     + ", ".join(p["name"] for p in wl["protocols"]))


def cmd_queue(args):
    ctx = _load_ctx(args)
    now_ts, ts_iso = _now()
    ctx["ts_iso"] = ts_iso
    reader, prices = _reader_prices()
    prev = monitor.load_snapshot(args.out)
    ctx["prev_snapshot"] = monitor.flatten_impls(prev)

    promoted, rejected = [], []
    for prot in ctx["watchlist"]["protocols"]:
        try:
            res = pipeline.assess_protocol(reader, prices, prot, ctx, now_ts)
        except Exception as e:
            rejected.append((prot["name"], f"error: {type(e).__name__}: {e}"))
            instrument.log_rejection(args.out, prot["name"], prot["name"], "error", str(e)[:120], ts_iso)
            continue
        if res["promote"]:
            promoted.append(res["dossier"])
        else:
            rejected.append((prot["name"], res["reason"]))
            instrument.log_rejection(args.out, prot["name"], prot["name"],
                                     res.get("selector", "none"), res["reason"], ts_iso)

    queue = pipeline.rank_queue(promoted)
    os.makedirs(os.path.join(args.out, "queue"), exist_ok=True)
    for i, d in enumerate(queue, 1):
        instrument.log_promotion(args.out, d, ts_iso)
        json.dump(d.to_dict(), open(os.path.join(args.out, "queue", f"{i:02d}_{d.protocol}.json"), "w"),
                  indent=2)
        open(os.path.join(args.out, "queue", f"{i:02d}_{d.protocol}.md"), "w").write(d.to_markdown())

    print(f"# Target queue — {ts_iso}  (etherscan+blockscout requests: {reader.request_count})\n")
    print(f"Promoted {len(queue)} / considered {len(ctx['watchlist']['protocols'])}. "
          f"Keep it short: a stage that promotes forty a week has deferred the decision.\n")
    for i, d in enumerate(queue, 1):
        print(f"{i}. {d.protocol:14s} EV≈${d.ev.rank_score:>12,.0f}  "
              f"[{d.primary_selector.selector}/{d.primary_selector.strength:.2f}]  "
              f"dup≈{d.duplicate_risk.probability:.2f}  value≈${d.economic.live_value_usd:,.0f}")
        print(f"     {d.ranking_basis}")
    if rejected:
        print("\n## Considered and NOT promoted (logged as negatives):")
        for name, reason in rejected:
            print(f"  - {name}: {reason}")
    print(f"\nDossiers written to {os.path.join(args.out,'queue')}/  (JSON + Markdown)")


def cmd_dossier(args):
    ctx = _load_ctx(args)
    now_ts, ts_iso = _now(); ctx["ts_iso"] = ts_iso
    reader, prices = _reader_prices()
    prev = monitor.load_snapshot(args.out)
    ctx["prev_snapshot"] = monitor.flatten_impls(prev)
    prot = _find_prot(ctx["watchlist"], args.protocol)
    res = pipeline.assess_protocol(reader, prices, prot, ctx, now_ts)
    if res["promote"]:
        print(res["dossier"].to_markdown())
    else:
        print(f"## {args.protocol} — NOT promoted\nreason: {res['reason']}")
        g = res.get("gate")
        if g:
            print(f"gate: venue={g.payment_venue} ceiling=${g.ceiling_usd:,.0f} "
                  f"live_value=${g.live_value_usd:,.0f} scope={g.in_scope} "
                  f"cost≈${res['est_cost']:,.0f}")


def cmd_gate(args):
    ctx = _load_ctx(args)
    reader, prices = _reader_prices()
    prot = _find_prot(ctx["watchlist"], args.protocol)
    g = apply_gate(reader, prices, prot["name"], ctx["programs"],
                   prot.get("value_addresses", []), est_cost_usd=args.cost,
                   in_scope=prot.get("scope_status", "unknown"))
    print(f"## Economic gate — {prot['name']}")
    print(f"1. payment venue : {g.payment_venue}  ({g.payment_url})")
    print(f"2. ceiling       : ${g.ceiling_usd:,.0f}   (floor ${g.severity_floor_usd:,.0f}; est cost ${args.cost:,.0f})")
    print(f"3. live value now: ${g.live_value_usd:,.0f}")
    for s in g.live_value_sources:
        if "note" in s:
            print(f"     * {s['note']}: {s.get('detail','')}")
        else:
            print(f"     - [{s['chain']}] {s['address']} {s['asset']}: {s['amount']} (~${s['amount_usd']:,.0f})")
    print(f"4. scope         : {g.in_scope}")
    print(f"=> gate {'PASS' if g.passed else 'FAIL: ' + '; '.join(g.failures)}")


def cmd_drift(args):
    ctx = _load_ctx(args)
    reader, _ = _reader_prices()
    prot = _find_prot(ctx["watchlist"], args.protocol)
    sig = config_drift.run(reader, prot["deployments"])
    print(f"## config-drift — {prot['name']}  (fired={sig.fired}, strength={sig.strength})")
    for r in sig.computed["readable_deployments"]:
        print(f"  {r['chain']:12s} impl {r['impl']}  skel …{r['skeleton'][-10:]}  {r['len']}B")
    for u in sig.computed["unreadable_deployments"]:
        print(f"  {u['chain']:12s} UNREADABLE: {u['reason'][:70]}")
    print("basis:", sig.rank_basis)


def cmd_snapshot(args):
    ctx = _load_ctx(args)
    now_ts, ts_iso = _now()
    reader, _ = _reader_prices()
    snap = monitor.take_snapshot(reader, ctx["watchlist"], now_ts, ts_iso)
    p = monitor.save_snapshot(args.out, snap)
    print(f"snapshot saved: {p}  ({len(snap['impls'])} watched proxies) @ {ts_iso}")
    for k, v in snap["impls"].items():
        print(f"  {k} -> {v.get('impl')}  [{v.get('method', v.get('error',''))}]")


def cmd_diff(args):
    ctx = _load_ctx(args)
    now_ts, ts_iso = _now()
    reader, _ = _reader_prices()
    prev = monitor.load_snapshot(args.out)
    if not prev:
        print("no prior snapshot; run `snapshot` first."); return
    curr = monitor.take_snapshot(reader, ctx["watchlist"], now_ts, ts_iso)
    changes = monitor.diff_snapshots(prev, curr)
    upgrades = [c for c in changes if c["change"] == "UPGRADED"]
    print(f"## monitor diff  (prev {prev.get('ts_iso','?')} -> now {ts_iso})")
    if not changes:
        print("no changes — nothing to promote from freshness this cycle.")
    for c in changes:
        if c["change"] == "UPGRADED":
            print(f"  UPGRADE  {c['protocol']} {c['key']}: {c['from']} -> {c['to']}  <== PROMOTION TRIGGER")
        else:
            print(f"  {c['change']}  {c['protocol']} {c['key']} -> {c['impl']}")
    if args.save and upgrades:
        monitor.save_snapshot(args.out, curr)
        print("snapshot advanced.")
    elif args.save:
        monitor.save_snapshot(args.out, curr)


def cmd_dormant(args):
    from .registers import DormantPathRegister
    reg = DormantPathRegister(os.path.join("data", "dormant_paths.jsonl"))
    reader, _ = _reader_prices()
    trig = reg.check(reader)
    if not trig:
        print("dormant-path register: no dormant path is currently live.")
    for t in trig:
        print(json.dumps(t, indent=2))


def cmd_rates(args):
    r = instrument.base_rates(args.out)
    rej = instrument.rejection_summary(args.out)
    if not r and not rej:
        print("no instrument log yet — run `queue` first, then record outcomes.")
        return
    print("## selector base-rates (retire the ones that don't earn)")
    for s, a in sorted(r.items(), key=lambda x: -x[1]["promoted"]):
        print(f"  {s:20s} promoted={a['promoted']} hit_rate={a['hit_rate']} "
              f"pay_rate={a['pay_rate']} roi={a['roi']}")
    if rej:
        print("## considered-and-rejected (the misses — recorded with equal care)")
        for s, c in sorted(rej.items(), key=lambda x: -x[1]):
            print(f"  {s:20s} rejected={c}")


def cmd_candidates(args):
    from . import candidates as C
    ctx = _load_ctx(args)
    now_ts, ts_iso = _now(); ctx["ts_iso"] = ts_iso
    reader, prices = _reader_prices()
    ctx["prev_snapshot"] = monitor.flatten_impls(monitor.load_snapshot(args.out))
    records = []
    for prot in ctx["watchlist"]["protocols"]:
        try:
            records.append(C.collect(reader, prices, prot, ctx, now_ts))
        except Exception as e:
            print(f"  ! {prot['name']}: {type(e).__name__}: {e}")
    # rank: promote/hold first by EV desc, rejected last
    def keyf(r):
        ev = r["ev"]["rank_score"] if r["ev"] else -1e18
        tier = 0 if r["decision"].startswith("PROMOTE") else (1 if r["decision"].startswith("HOLD") else 2)
        return (tier, -ev)
    records.sort(key=keyf)
    md = C.render_markdown(records, ts_iso, reader.request_count)
    os.makedirs(args.out, exist_ok=True)
    md_path = os.path.join(args.out, "candidates.md")
    json_path = os.path.join(args.out, "candidates.json")
    from .config import redact
    open(md_path, "w").write(redact(md))
    open(json_path, "w").write(redact(json.dumps({"generated_at": ts_iso, "candidates": records}, indent=2)))
    print(md)
    print(f"\n[written to {md_path} and {json_path}]")


def cmd_selftest(args):
    from . import _selftest
    _selftest.run()


def build_parser():
    p = argparse.ArgumentParser(prog="targetsel", description=__doc__)
    p.add_argument("--watchlist", default="watchlist/watchlist.yaml")
    p.add_argument("--programs", default="data/programs.json")
    p.add_argument("--known-good", dest="known_good", default="data/known_good_hashes.json")
    p.add_argument("--out", default=os.environ.get("TARGETSEL_OUT", "out"))
    p.add_argument("--fresh-window", type=float, default=30.0)
    p.add_argument("--min-ev", dest="min_ev", type=float, default=0.0)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("queue").set_defaults(func=cmd_queue)
    d = sub.add_parser("dossier"); d.add_argument("protocol"); d.set_defaults(func=cmd_dossier)
    g = sub.add_parser("gate"); g.add_argument("protocol"); g.add_argument("--cost", type=float, default=1500.0); g.set_defaults(func=cmd_gate)
    dr = sub.add_parser("drift"); dr.add_argument("protocol"); dr.set_defaults(func=cmd_drift)
    sub.add_parser("snapshot").set_defaults(func=cmd_snapshot)
    df = sub.add_parser("diff"); df.add_argument("--save", action="store_true"); df.set_defaults(func=cmd_diff)
    sub.add_parser("dormant").set_defaults(func=cmd_dormant)
    sub.add_parser("rates").set_defaults(func=cmd_rates)
    sub.add_parser("candidates").set_defaults(func=cmd_candidates)
    sub.add_parser("selftest").set_defaults(func=cmd_selftest)
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
