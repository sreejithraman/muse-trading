#!/usr/bin/env python3
"""Premarket check on queued names (rule 2026-11-24 machinery).

Runs 8:00 AM ET weekdays, before the 9:40 session. Checks overnight moves
on idea-inbox PENDING names + pending theses (armed and draft) and writes a
brief note the session can read — ONLY if something moved. Silent otherwise.

Flags a name when, vs its previous close:
  - premarket move >= 5% either way, OR
  - (armed trigger only) premarket price is outside its firing band
    [washout_low, max_price] — or, for a gap-and-hold converted trigger,
    above the pullback level (hold_high_close less PULLBACK_PCT; the
    original max_price no longer applies) or already inside pullback
    range. The trigger is dead, un-fireable, or live before the open.

The script does prices only. News triage is the cron worker's job, only for
flagged names (browser.search). The script never places orders.

It also checks hook health (rule 2026-12-28): circuit-watch died
2026-12-23 with admission_refused and nobody noticed for five days, which
cost the armed EPAC trigger its 2026-12-28 fire. A hook whose latest
invocation was refused/errored, or that has not run at all, flags here at
8:00 AM so it can be restored before the open instead of discovered at
the close review.

Usage:
  premarket.py [--dry-run] [--test-quotes PATH]
  --dry-run prints the note it would write, writes nothing.
  --test-quotes loads {SYM: {"premarket": px, "prev_close": px}} instead of
  the live MCP fetch (verification only).
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date as date_cls
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import triggers as trigger_mod  # noqa: E402
from checkin import _refresh_token  # noqa: E402

MCP_PY = str(Path.home() / "workspace/robinhood-mcp/.venv/bin/python")
MCP_TOOL = str(Path.home() / "workspace/robinhood-mcp/mcp_tool.py")
INBOX = (Path.home() / "workspace/goals/agentic-account-trading-operation"
         / "hidden_files/idea-inbox.md")
OUT_DIR = (Path.home() / "workspace/goals/agentic-account-trading-operation"
           / "hidden_files")

MOVE_PCT = 5.0  # flag an overnight move at or beyond this
HOOK_LOG_DIR = Path.home() / "hooks/logs"
HOOKS = ("circuit-watch", "headline-watch")
DEAD_OUTCOMES = {"admission_refused", "error", "failed"}


def hook_alerts(log_dir: Path = HOOK_LOG_DIR) -> list[str]:
    """Dead-hook alerts from each hook's latest logged invocation.

    Only the latest outcome matters: a refusal/error as the most recent
    entry means the hook is not polling now, whatever it did before.
    Age is deliberately not judged — circuit-watch legitimately idles
    overnight and on weekends, so a stale timestamp alone is not death.
    """
    alerts = []
    for hook in HOOKS:
        log = log_dir / f"{hook}.jsonl"
        if not log.is_file():
            alerts.append(f"{hook}: no invocation log at {log} — "
                          f"hook has never run or log was lost")
            continue
        last = None
        for line in log.read_text(errors="replace").splitlines():
            line = line.strip()
            if line:
                last = line
        if last is None:
            alerts.append(f"{hook}: invocation log is empty — "
                          f"hook has never run")
            continue
        try:
            entry = json.loads(last)
        except ValueError:
            alerts.append(f"{hook}: latest log entry is unparseable — "
                          f"verify the hook is polling")
            continue
        outcome = str(entry.get("outcome") or "")
        if outcome in DEAD_OUTCOMES:
            err = str(entry.get("error") or "").strip()
            alerts.append(
                f"{hook}: DEAD — latest invocation outcome "
                f"{outcome!r}" + (f" ({err})" if err else "")
                + "; restore it before the open (hooks.update) or "
                  "armed triggers and tripwires will not poll today")
    return alerts


def inbox_pending() -> list[str]:
    """Tickers in the idea inbox whose entry has no PROCESSED status."""
    if not INBOX.is_file():
        return []
    text = INBOX.read_text()
    out = []
    for m in re.finditer(r"^## ([A-Z]{1,5})\b", text, re.M):
        section = text[m.start():]
        nxt = re.search(r"^## ", section[10:], re.M)
        body = section[:10 + nxt.start()] if nxt else section
        if "PROCESSED" not in body:
            out.append(m.group(1))
    return out


def queued_names() -> dict[str, dict]:
    """{ticker: {pending: raw-or-None}} for inbox PENDING + pending theses."""
    names: dict[str, dict] = {}
    for t in inbox_pending():
        names[t] = {"pending": None}
    pendings, _ = trigger_mod.load_pending()
    for raw in pendings:
        if raw.get("status") in ("armed", "draft"):
            names[raw["ticker"]] = {"pending": raw}
    return names


def fetch_premarket(tickers: list[str]) -> dict[str, dict]:
    """Live quotes via Robinhood MCP, preferring the premarket print.

    Returns {symbol: {premarket, prev_close}}; premarket is None when the
    name has no non-regular-hours trade (e.g. no premarket session yet).
    """
    env = dict(os.environ, NO_PROXY="", no_proxy="")
    for attempt in range(2):
        try:
            out = subprocess.run(
                [MCP_PY, MCP_TOOL, "get_equity_quotes",
                 json.dumps({"symbols": tickers})],
                capture_output=True, text=True, timeout=60, env=env)
            if "JWT verification failed" in out.stdout and attempt == 0:
                if _refresh_token():
                    continue
                return {}
            data = json.loads(out.stdout).get("data", {}).get("results", [])
            quotes = {}
            for r in data:
                q = r.get("quote", {})
                sym = q.get("symbol", "")
                pm = q.get("last_non_reg_trade_price")
                prev = q.get("previous_close")
                if sym and prev:
                    quotes[sym] = {
                        "premarket": float(pm) if pm else None,
                        "prev_close": float(prev),
                    }
            return quotes
        except Exception as e:  # noqa: BLE001
            if attempt == 0 and _refresh_token():
                continue
            print(f"(premarket fetch failed: {e})", file=sys.stderr)
            return {}
    return {}


def evaluate(names: dict[str, dict],
             quotes: dict[str, dict]) -> list[dict]:
    """Flagged names with reasons. Empty list = silent, nothing to write."""
    flags = []
    for sym, info in sorted(names.items()):
        q = quotes.get(sym)
        if not q:
            continue
        pm, prev = q["premarket"], q["prev_close"]
        if pm is None or not prev:
            continue  # no premarket print — nothing moved overnight
        move = (pm / prev - 1) * 100
        reasons = []
        if abs(move) >= MOVE_PCT:
            reasons.append(f"premarket {move:+.1f}% vs prev close "
                           f"${prev:.2f} -> ${pm:.2f}")
        raw = info["pending"]
        # An armed-but-expired trigger (status flips lag the calendar)
        # still earns a move flag — today is usually its post-event
        # ruling day — but it must never be described as fireable.
        # (2026-12-18: MU expired Dec 17 by design, yet the note called
        # it "in firing range" because expiry was never checked here.)
        expires = str((raw or {}).get("expires") or "")
        if (raw and raw.get("status") == "armed" and expires
                and expires < date_cls.today().isoformat()):
            if reasons:
                reasons.append(
                    f"trigger expired {expires} — any entry today is a "
                    f"fresh judged ruling, not a mechanical fire")
        elif raw and raw.get("status") == "armed":
            entry = raw.get("entry") or {}
            try:
                wl = float(entry["washout_low"])
                conv = trigger_mod._conversion(raw)
                if pm < wl:
                    reasons.append(f"premarket ${pm:.2f} below washout low "
                                   f"${wl:.2f} — stabilization broken")
                elif conv:
                    # Converted (gap-and-hold): max_price/reference_close
                    # no longer apply; the pullback level is the ceiling
                    # (triggers.evaluate_trigger, rule 2026-12-04).
                    # triggers.advance() ratchets hold_high_close to the
                    # highest close since conversion, but it runs at the
                    # 9:40 check-in — after this 8:00 note. Yesterday's
                    # close (prev_close) is the newest bar advance() will
                    # fold in today, so judge against the ratcheted level
                    # the hook will actually use, not the stored one.
                    # (2026-12-17: MU stored $743.26 -> $720.96 level,
                    # but Dec 16's $801.79 close ratchets it to $777.74.)
                    hold_high = float(conv["hold_high_close"])
                    ref = float(entry.get("reference_close") or 0)
                    if prev > ref:
                        hold_high = max(hold_high, prev)
                    level = hold_high * (1 - trigger_mod.PULLBACK_PCT / 100)
                    if pm > level:
                        reasons.append(
                            f"premarket ${pm:.2f} above pullback level "
                            f"${level:.2f} ({trigger_mod.PULLBACK_PCT:.0f}% "
                            f"below hold high ${hold_high:.2f}) — no "
                            f"pullback yet, trigger can't fire unless it "
                            f"dips to the level")
                    else:
                        reasons.append(
                            f"premarket ${pm:.2f} at/below pullback level "
                            f"${level:.2f} — converted trigger is in "
                            f"firing range if the hook's gap/low checks pass")
                else:
                    mx = float(entry["max_price"])
                    if pm > mx:
                        reasons.append(f"premarket ${pm:.2f} above max price "
                                       f"${mx:.2f} — trigger un-fireable today")
            except (KeyError, TypeError, ValueError):
                pass
        if reasons:
            flags.append({"symbol": sym, "premarket": pm,
                          "prev_close": prev, "move_pct": round(move, 2),
                          "reasons": reasons})
    return flags


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--test-quotes", default=None)
    ap.add_argument("--force", action="store_true",
                    help="run even on a market holiday (manual use)")
    args = ap.parse_args()

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import market_calendar
    if (not args.force and not args.test_quotes
            and not market_calendar.is_trading_day(date_cls.today())):
        print(f"skipped: {market_calendar.closed_reason(date_cls.today())} "
              f"— no premarket on a closed day (rule 2026-12-24)")
        return 0

    names = queued_names()
    if args.test_quotes:
        raw = json.loads(Path(args.test_quotes).read_text())
        quotes = {s: {"premarket": v.get("premarket"),
                      "prev_close": v.get("prev_close")}
                  for s, v in raw.items()}
    else:
        quotes = fetch_premarket(sorted(names)) if names else {}

    flags = evaluate(names, quotes)
    alerts = hook_alerts()
    today = date_cls.today().isoformat()
    summary = {"date": today, "checked": sorted(names),
               "flags": flags, "hook_alerts": alerts}
    print(json.dumps(summary, indent=1))
    if not flags and not alerts:
        return 0
    lines = [f"# Premarket — {today}", ""]
    if alerts:
        lines += ["## ⚠ Hook health — restore before the open", ""]
        lines += [f"- {a}" for a in alerts]
        lines.append("")
    lines += ["Overnight moves on queued names (idea inbox PENDING + pending "
              "theses). The 9:40 session owns the decision; this is the read.",
              ""]
    for f in flags:
        lines.append(f"- **{f['symbol']}** ${f['premarket']:.2f} "
                     f"({f['move_pct']:+.1f}% vs ${f['prev_close']:.2f}): "
                     + "; ".join(f["reasons"]))
    note = "\n".join(lines) + "\n"
    if args.dry_run:
        print("--- note that would be written ---")
        print(note)
        return 0
    out = OUT_DIR / f"premarket-{today}.md"
    out.write_text(note)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
