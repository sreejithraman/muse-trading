#!/usr/bin/env python3
"""Unified position check-in: the one routine every session and alert uses.

Loads thesis red lines, pulls live quotes, and emits a verdict per holding:
  act     - price at or below a price red line (thesis says exit/decide NOW)
  alert   - within 2% above a red line, or intraday move <= -5% (needs triage)
  quiet   - checked, everything within bounds
  unknown - quotes unavailable for this holding (data failure, NOT a clean bill)

`data_quality` is ok / degraded / none depending on how many symbols got
quotes. A blind read must never be reported as "all clear" — see TRIGGERS.md.

Modes:
  --mode light   quotes + red lines + verdict        (midday check, hook worker)
  --mode full    light + per-holding context lines   (morning session starting point)
  --emit-watchlist PATH
                 write {"levels":[{symbol, red_lines:[...], warn_pct}], ...}
                 for the circuit-watch hook's 15-min poll

Exit code: 0 always (verdict is data, not failure). Never places orders.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import date, datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "thesis"))
from models import load_all  # noqa: E402

MCP_PY = str(Path.home() / "workspace/robinhood-mcp/.venv/bin/python")
MCP_TOOL = str(Path.home() / "workspace/robinhood-mcp/mcp_tool.py")

ALERT_PCT = 2.0   # within this % above a red line -> alert
DROP_PCT = -5.0   # intraday move at or below this -> alert


RH_DIR = Path.home() / "workspace/robinhood-mcp"


def _refresh_token() -> bool:
    """One-shot OAuth refresh grant against the stored refresh_token.

    The access token expires overnight (JWT verification failed); this is the
    4th occurrence (9/24, 10/1, 10/8, 10/16). Refreshing here — once, then
    retrying the MCP call — ends the recurring friction on the check-in path.
    """
    try:
        from urllib.parse import urlencode
        from urllib import request as rq

        state = json.loads((RH_DIR / ".oauth_state.json").read_text())
        tokp = RH_DIR / ".tokens.json"
        tokens = json.loads(tokp.read_text())
        data = urlencode({
            "grant_type": "refresh_token",
            "refresh_token": tokens["refresh_token"],
            "client_id": state["client_id"],
        }).encode()
        req = rq.Request(state["token_endpoint"], data=data, method="POST")
        with rq.urlopen(req, timeout=20) as r:
            new = json.loads(r.read().decode())
        tokens["access_token"] = new.get("access_token", tokens["access_token"])
        if new.get("refresh_token"):
            tokens["refresh_token"] = new["refresh_token"]
        tokp.write_text(json.dumps(tokens))
        os.chmod(tokp, 0o600)
        print("(access token refreshed)", file=sys.stderr)
        return True
    except Exception as e:  # noqa: BLE001
        print(f"(token refresh failed: {e})", file=sys.stderr)
        return False


def fetch_quotes(tickers: list[str]) -> dict[str, dict]:
    """Live quotes via Robinhood MCP. Returns {symbol: {price, prev_close}}."""
    env = dict(os.environ, NO_PROXY="", no_proxy="")
    for attempt in range(2):
        try:
            out = subprocess.run(
                [MCP_PY, MCP_TOOL, "get_equity_quotes", json.dumps({"symbols": tickers})],
                capture_output=True, text=True, timeout=60, env=env,
            )
            if "JWT verification failed" in out.stdout and attempt == 0:
                if _refresh_token():
                    continue
                return {}
            data = json.loads(out.stdout).get("data", {}).get("results", [])
            quotes = {}
            for r in data:
                q = r.get("quote", {})
                sym = q.get("symbol", "")
                px = q.get("last_trade_price") or q.get("last_non_reg_trade_price")
                if px:
                    quotes[sym] = {
                        "price": float(px),
                        "prev_close": float(q.get("previous_close") or 0) or None,
                    }
            return quotes
        except Exception as e:  # noqa: BLE001
            if attempt == 0 and _refresh_token():
                continue
            print(f"(quote fetch failed: {e})", file=sys.stderr)
            return {}
    return {}


def evaluate() -> dict:
    # Exited theses are history, not positions: scoring them produces stale
    # verdicts (e.g. ARWR/RKLB firing `act` after the 2026-10-15 exits).
    # Two status spellings exist: the session's fill flow writes CLOSED
    # transiently, then finalizes to EXITED; the check must exclude both
    # or a watchlist emitted mid-flow keeps flagging dead names.
    theses = [t for t in load_all() if t.status not in ("CLOSED", "EXITED")]
    tickers = [t.ticker for t in theses]
    quotes = fetch_quotes(tickers)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    holdings = []
    worst = "quiet"
    rank = {"quiet": 0, "unknown": 1, "alert": 2, "act": 3}

    for t in theses:
        q = quotes.get(t.ticker, {})
        px = q.get("price")
        prev = q.get("prev_close")
        verdict, reasons = "quiet", []
        dist = {}
        today_iso = date.today().isoformat()
        # Judgment pauses: a red line with suspended_until >= today is ignored
        # here (its revision lives in the thesis decisions log). Thesis-break
        # (non-price) triggers are never paused — only mechanical price levels.
        active_rls = [rl for rl in t.red_lines
                      if not (rl.suspended_until and rl.suspended_until >= today_iso)]
        if not px:
            verdict, reasons = "unknown", ["quote fetch failed"]
        else:
            for rl in active_rls:
                if rl.price_level:
                    d = (px / rl.price_level - 1) * 100
                    dist[rl.trigger[:48]] = round(d, 2)
                    if px <= rl.price_level:
                        if rl.close_based:
                            # Intraday touch of a close-based line is not
                            # actionable: only the closing print fires it
                            # (2026-11-20: 4th false-positive `act` on SOFI
                            # $13.50 intraday touches). Demote to alert and
                            # keep scanning for a live (non-close-based)
                            # breach, which still means act.
                            verdict, reasons = "alert", [f"below close-based red line intraday (fires only on close): {rl.trigger[:60]}"]
                            continue
                        verdict, reasons = "act", [f"at/below red line: {rl.trigger[:60]}"]
                        break
                    if d <= ALERT_PCT:
                        verdict = "alert"
                        reasons.append(f"{d:.1f}% above red line: {rl.trigger[:48]}")
            if prev:
                move = (px / prev - 1) * 100
                if move <= DROP_PCT and verdict != "act":
                    verdict = "alert"
                    reasons.append(f"intraday {move:.1f}%")
        holdings.append({
            "ticker": t.ticker,
            "price": round(px, 2) if px else None,
            "verdict": verdict,
            "reasons": reasons,
            "red_line_dist_pct": dist,
            "status": t.status,
        })
        if rank[verdict] > rank[worst]:
            worst = verdict

    got = sum(1 for h in holdings if h["price"] is not None)
    data_quality = "ok" if got == len(holdings) else ("degraded" if got else "none")

    return {"as_of_utc": now, "date": date.today().isoformat(),
            "overall": worst, "data_quality": data_quality,
            "holdings": holdings}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", default="light", choices=["light", "full"])
    ap.add_argument("--emit-watchlist", default=None)
    args = ap.parse_args()

    if args.emit_watchlist:
        theses = [t for t in load_all() if t.status not in ("CLOSED", "EXITED")]
        today_iso = date.today().isoformat()
        levels = []
        for t in theses:
            pls = sorted({(rl.price_level, rl.close_based) for rl in t.red_lines
                          if rl.price_level
                          and not (rl.suspended_until and rl.suspended_until >= today_iso)})
            # Emit the level even with no active red lines: the hook's -5%
            # drop tripwire is symbol-level and must keep watching the name.
            levels.append({"symbol": t.ticker,
                           "red_lines": [{"level": p, "close_based": cb}
                                         for p, cb in pls],
                           "warn_pct": ALERT_PCT, "drop_pct": DROP_PCT})
        # Pre-registered entry triggers (rule 2026-11-24): only `armed`
        # triggers with expiry >= today emit. Drafts never emit; expired
        # triggers die silently here (no silent extension — except the
        # gap-and-hold conversion, rule 2026-12-04, advanced below).
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import triggers as trigger_mod
        # Advance gap-and-hold conversion state before emitting: a trigger
        # that gapped beyond the guard / ran above max price and held 2
        # closes above its reference close converts to a half-size
        # pullback entry with expiry extended 5 sessions. Bars are
        # fetched here; triggers.advance() stays network-free. Any
        # failure degrades to no-advance, loudly — never blocks the emit.
        try:
            pendings, _ = trigger_mod.load_pending()
            armed_syms = [p["ticker"] for p in pendings
                          if p.get("status") == "armed"]
            if armed_syms:
                sys.path.insert(0, str(Path(__file__).resolve().parent.parent
                                       / "data"))
                import bars as bars_mod
                bars_by_symbol = {}
                for sym in armed_syms:
                    try:
                        bars_by_symbol[sym] = bars_mod.fetch_daily(
                            sym, range_="1mo")
                    except Exception as e:  # noqa: BLE001
                        print(f"WARNING: {sym}: bars fetch failed ({e}) — "
                              "conversion not advanced", file=sys.stderr)
                notes, adv_warns = trigger_mod.advance(
                    today_iso, bars_by_symbol)
                for n in notes:
                    print(f"trigger advance: {n}", file=sys.stderr)
                for w in adv_warns:
                    print(f"WARNING: {w}", file=sys.stderr)
        except Exception as e:  # noqa: BLE001
            print(f"WARNING: trigger advance failed ({e}) — emitting "
                  "without conversion update", file=sys.stderr)
        trigs, trig_warns = trigger_mod.armed_triggers(today_iso)
        for w in trig_warns:
            print(f"WARNING: {w}", file=sys.stderr)
        Path(args.emit_watchlist).parent.mkdir(parents=True, exist_ok=True)
        Path(args.emit_watchlist).write_text(json.dumps(
            {"generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
             "levels": levels, "triggers": trigs,
             "trigger_warnings": trig_warns}, indent=1))
        print(f"wrote {args.emit_watchlist} ({len(levels)} symbols, "
              f"{len(trigs)} armed triggers)")
        return 0

    rep = evaluate()
    if args.mode == "full":
        print(f"# check-in {rep['date']} ({rep['as_of_utc']}) overall: {rep['overall'].upper()}")
        for h in rep["holdings"]:
            px = f"${h['price']:.2f}" if h["price"] else "(no quote)"
            why = (" — " + "; ".join(h["reasons"])) if h["reasons"] else ""
            print(f"- {h['ticker']:<6} {px:>10} [{h['verdict'].upper():5}]{why}")
    print(json.dumps(rep))
    return 0


if __name__ == "__main__":
    sys.exit(main())
