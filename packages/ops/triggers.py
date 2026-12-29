#!/usr/bin/env python3
"""Pre-registered entry triggers (rule 2026-11-24; loosened 2026-12-04).

A pending thesis in packages/thesis/pending/<TICKER>.yaml may carry an entry
trigger. When it fires during market hours, the entry executes without a
9:40 session deliberation — the judgment was registered before the event.

STABILIZATION — evaluated by the circuit-watch at a 15-min poll in core
hours only (at or after 10:00 AM ET and before 4:00 PM ET; the upper
bound was made explicit 2026-12-04 so the 23/5 headline-watch extension
can never leak an entry into the night session — previously the hook's
16:00 gate was the only thing keeping triggers core-hours); ALL must hold:
  1. not a gap day: today's open within +/-5% of prior close
     (widened from +/-3% on 2026-12-04 — the MRVL trigger gapped three
     straight sessions and expired unfired; see RULES_CHANGELOG)
  2. no retest: today's intraday low so far > washout low
  3. reclaimed: current price >= reference close (washout-day close)
  4. hard cap: current price <= max_price (never chase above it)
Fire once per symbol per day (dedup lives in the hook's seen-state).

GAP-AND-HOLD CONVERSION (rule 2026-12-04): a trigger that cannot fire
because price gapped beyond the guard or ran above max_price no longer
simply expires. After 2 consecutive closes holding above the reference
close (with at least one of those sessions un-fireable for gap/cap
reasons, earned on or before the original expiry), it converts: expiry
extends 5 sessions from conversion and it arms a PULLBACK entry that
fires on the first subsequent stabilization poll (core hours only,
>=10:00 AM and <4:00 PM ET, open
within +/-5% of prior close, intraday low above the washout low) where
price is >=3% below the hold-period highest close. Converted entries
size at HALF the normal notional (extended momentum = weaker entry) and
the red line re-anchors at the pullback low at fire time, floored to at
least 1x ATR(14) below entry (rule 2026-12-23: the raw pullback low put
NVDA's stop ~0.2x ATR from entry, inside one normal day's range, and it
noise-triggered within a day) and never below the registered red line
(the thesis kill still bounds the widening); the max_price
cap and reference-close check do not apply to the pullback (the pullback
depth + half size are the guards). No pullback within the 5-session
window -> it dies as before. Sreejith can cancel anytime (status:
cancelled).

CATALYST CAP (rule 2026-12-28): for an earnings-catalyst trigger the
converted expiry never extends past the ORIGINAL expiry. Sessions set
that expiry at the session before the print precisely so the trigger
cannot buy the post-print reaction ungraded (MU precedent), but the
+5-session extension silently overrode it and every arming since GBX/JEF
carried a manual "a session must cap or cancel" note. The original
expiry already encodes the session's judgment (before-open vs
after-close print), so it is the cap; the pullback window is whatever
remains between conversion and that date, possibly zero. Live-process
catalysts (NVDA) keep the full 5-session extension — there is no single
print to grade.

Conversion state persists in the pending YAML under entry.conversion,
written by advance() (called from checkin.py --emit-watchlist each
morning, bars injected by the caller). This module stays pure logic
(no orders, no network): the hook imports evaluate_trigger, the
check-in emits from armed_triggers and advances conversion state, and
the tests exercise it directly. Only `armed` triggers with expiry >=
today are ever emitted (a converted trigger's expiry is its extended
pullback deadline).
"""
from __future__ import annotations

import math
import re
import sys
from datetime import date as date_cls, timedelta
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import market_calendar  # noqa: E402

PENDING_DIR = Path(__file__).resolve().parent.parent / "thesis" / "pending"

GAP_PCT = 5.0       # today's open must be within +/-5% of prior close
EARLIEST_HHMM = 1000  # no trigger fires in the first 30 min of the session
LATEST_HHMM = 1600    # core hours only: no fire at/after the session
                      # close (explicit 2026-12-04; entries never fire in
                      # the extended/night session — see RULES_CHANGELOG).
                      # The bound is the day's actual close: 13:00 on an
                      # early-close day, no fire at all on a holiday
                      # (rule 2026-12-24, market_calendar).

# Gap-and-hold conversion (rule 2026-12-04)
HOLD_CLOSES = 2            # consecutive closes above reference_close
PULLBACK_PCT = 3.0         # fire >=3% below hold-period highest close
CONVERTED_SIZE_FACTOR = 0.5
PULLBACK_WINDOW_SESSIONS = 5  # expiry extends this many sessions
CONVERTED_MIN_STOP_ATR = 1.0  # converted stop sits >= this many ATRs
                              # below entry (rule 2026-12-23, NVDA
                              # postmortem: raw pullback-low anchor was
                              # ~0.2x ATR and noise-triggered)


def load_pending() -> tuple[list[dict], list[str]]:
    """All pending files + warnings for malformed ones (never crash the emitter).

    Returns (pendings, warnings). Each pending is the raw YAML dict.
    """
    pendings, warnings = [], []
    if not PENDING_DIR.is_dir():
        return pendings, warnings
    for p in sorted(PENDING_DIR.glob("*.yaml")):
        try:
            raw = yaml.safe_load(p.read_text()) or {}
        except Exception as e:  # noqa: BLE001
            warnings.append(f"{p.name}: unparsable ({e}) — skipped")
            continue
        if not isinstance(raw, dict) or not raw.get("ticker"):
            warnings.append(f"{p.name}: no ticker — skipped")
            continue
        raw["_file"] = p.name
        pendings.append(raw)
    return pendings, warnings


def _conversion(raw: dict) -> dict | None:
    conv = (raw.get("entry") or {}).get("conversion")
    return conv if isinstance(conv, dict) and conv.get("converted_on") else None


def armed_triggers(today: str | None = None) -> tuple[list[dict], list[str]]:
    """Triggers live right now: status == 'armed' and expiry >= today.

    Each entry is the watchlist shape the hook evaluates:
    {symbol, reference_close, washout_low, max_price, red_line, expires,
     converted, size_factor, hold_high_close}.
    """
    today = today or date_cls.today().isoformat()
    pendings, warnings = load_pending()
    out = []
    for raw in pendings:
        if raw.get("status") != "armed":
            continue
        exp = str(raw.get("expires") or "")
        if exp and exp < today:
            continue  # died at expiry — no silent extension
        entry = raw.get("entry") or {}
        conv = _conversion(raw)
        try:
            out.append({
                "symbol": raw["ticker"],
                "reference_close": float(entry["reference_close"]),
                "washout_low": float(entry["washout_low"]),
                "max_price": float(entry["max_price"]),
                "red_line": float(entry["red_line"]),
                "expires": exp,
                "converted": conv is not None,
                "size_factor": (float(conv.get("size_factor",
                                               CONVERTED_SIZE_FACTOR))
                                if conv else 1.0),
                "hold_high_close": (float(conv["hold_high_close"])
                                    if conv else None),
            })
        except (KeyError, TypeError, ValueError):
            warnings.append(
                f"{raw.get('_file', raw['ticker'])}: armed but entry levels "
                "incomplete — skipped (arm it with full levels or cut it)")
    return out, warnings


def converted_red_line(entry_price: float, pullback_low: float,
                       atr: float | None,
                       registered_red_line: float | None = None) -> float:
    """Red line for a converted pullback entry (rule 2026-12-23).

    The pullback low is the structural anchor, but never tighter than
    CONVERTED_MIN_STOP_ATR x ATR(14) below entry: a stop inside one
    normal day's range is noise-triggered, not thesis-triggered (NVDA
    2026-12-22: entry $135.78, pullback low $133.89, ATR $9.07 — the
    $1.89 stop fired at the next open). Widening is bounded below by
    the registered red line: the thesis kill is never widened past.
    Sizing must use THIS line's stop distance, so the wider stop is
    paid for in smaller notional whenever the risk cap binds (and
    stays inside the cap when base notional binds instead).

    Raises ValueError when ATR is unavailable (no blind tight stop —
    the worker stands down and reports) or when the pullback low is
    already at/below the registered kill (the entry premise is gone).
    """
    if entry_price <= 0 or pullback_low <= 0:
        raise ValueError("entry_price and pullback_low must be positive")
    if not atr or atr <= 0:
        raise ValueError("ATR unavailable — cannot floor the converted "
                         "red line; stand down, no blind tight stop")
    if registered_red_line and pullback_low <= registered_red_line:
        raise ValueError(
            f"pullback low ${pullback_low:.2f} at/below registered red "
            f"line ${registered_red_line:.2f} — entry premise gone")
    line = min(pullback_low,
               entry_price - CONVERTED_MIN_STOP_ATR * atr)
    if registered_red_line:
        line = max(line, registered_red_line)
    # Floor to the cent: rounding must never tighten the stop.
    return math.floor(line * 100) / 100


def evaluate_trigger(trig: dict, price: float, today_open: float | None,
                     today_low: float | None, prev_close: float | None,
                     hhmm_et: int,
                     today: str | None = None) -> tuple[bool, str]:
    """STABILIZATION, or PULLBACK for a converted trigger.

    Returns (fired, reason). Converted triggers ignore max_price and
    reference_close; the pullback depth is the guard (rule 2026-12-04).
    Expiry is enforced here, at fire time, not only when the watchlist
    is emitted: a stale watchlist (morning session delayed or failed)
    must never fire a trigger that died at yesterday's close.
    (2026-12-18: MU's trigger expired Dec 17 by design so the post-print
    reaction would be judged fresh, but it was still sitting in the
    watchlist the hook polls, with no expiry check in this path.)
    """
    today = today or date_cls.today().isoformat()
    expires = str(trig.get("expires") or "")
    if expires and expires < today:
        return False, (f"expired {expires} — died at expiry, no fire; "
                       f"any entry is a fresh judged ruling")
    close_hhmm = market_calendar.session_close_hhmm(today)
    if close_hhmm is None:
        return False, (f"{market_calendar.closed_reason(today)} — "
                       f"triggers fire in a live session only")
    if hhmm_et < EARLIEST_HHMM:
        return False, "before 10:00 ET — open noise, not stabilization"
    if hhmm_et >= close_hhmm:
        return False, (f"at/after {close_hhmm // 100:02d}:"
                       f"{close_hhmm % 100:02d} ET session close — "
                       f"triggers fire in core hours only, never in "
                       f"the extended/night session")
    if prev_close is None or today_open is None or today_low is None:
        return False, "missing open/low/prev-close — cannot judge, no fire"
    if abs(today_open / prev_close - 1) * 100 > GAP_PCT:
        return False, (f"gap day: open ${today_open:.2f} vs prev close "
                       f"${prev_close:.2f} — no chasing gaps")
    if today_low <= trig["washout_low"]:
        return False, (f"retested washout low: today low ${today_low:.2f} "
                       f"<= ${trig['washout_low']:.2f}")
    if trig.get("converted"):
        hold_high = trig.get("hold_high_close")
        if not hold_high:
            return False, "converted but no hold_high_close — cannot judge"
        pullback_level = hold_high * (1 - PULLBACK_PCT / 100)
        if price > pullback_level:
            return False, (f"no pullback yet: ${price:.2f} > "
                           f"${pullback_level:.2f} ({PULLBACK_PCT:.0f}% "
                           f"below hold high ${hold_high:.2f})")
        return True, (f"PULLBACK (converted, half size): ${price:.2f} is "
                      f">= {PULLBACK_PCT:.0f}% below hold high "
                      f"${hold_high:.2f}, held above washout low "
                      f"${trig['washout_low']:.2f}; red line re-anchors "
                      f"at pullback low ${today_low:.2f}, floored to "
                      f">={CONVERTED_MIN_STOP_ATR:.0f}x ATR below entry "
                      f"via converted_red_line() (rule 2026-12-23)")
    if price < trig["reference_close"]:
        return False, (f"below reference close: ${price:.2f} < "
                       f"${trig['reference_close']:.2f}")
    if price > trig["max_price"]:
        return False, (f"above max price: ${price:.2f} > "
                       f"${trig['max_price']:.2f} — hard cap, no chase")
    return True, (f"STABILIZED: ${price:.2f} reclaimed ref close "
                  f"${trig['reference_close']:.2f}, held above washout low "
                  f"${trig['washout_low']:.2f}, under max "
                  f"${trig['max_price']:.2f}")


def _add_sessions(start: date_cls, n: int) -> date_cls:
    """start + n trading sessions (weekends and holidays skipped via
    market_calendar; rule 2026-12-24 — a holiday in the window used to
    make the pullback deadline one session generous)."""
    return market_calendar.add_sessions(start, n)


def _conversion_check(raw: dict, bars: list[dict],
                      today: str) -> dict | None:
    """Should this armed trigger convert today? bars = daily OHLC dicts
    (date/open/close), oldest first, completed sessions only (date <
    today). Returns the conversion block to persist, or None."""
    entry = raw.get("entry") or {}
    try:
        ref = float(entry["reference_close"])
        max_price = float(entry["max_price"])
    except (KeyError, TypeError, ValueError):
        return None
    expires = str(raw.get("expires") or "")
    done = [b for b in bars if str(b.get("date", ""))[:10] < today]
    if len(done) < HOLD_CLOSES + 1:
        return None
    hold = done[-HOLD_CLOSES:]
    if any(float(b["close"]) <= ref for b in hold):
        return None  # not holding above the reference close
    if expires and str(hold[-1]["date"])[:10] > expires:
        return None  # hold completed after expiry — it died, no revival
    # At least one hold session must have been un-fireable for the reason
    # conversion exists: gapped beyond the guard or ran above max price.
    un_fireable = False
    for i in range(len(done) - HOLD_CLOSES, len(done)):
        prev_close = float(done[i - 1]["close"])
        gap = abs(float(done[i]["open"]) / prev_close - 1) * 100
        if gap > GAP_PCT or float(done[i]["close"]) > max_price:
            un_fireable = True
    if not un_fireable:
        return None  # it could have fired normally; no conversion earned
    # Hold-period highest close: the current consecutive run above ref.
    run = []
    for b in reversed(done):
        if float(b["close"]) > ref:
            run.append(float(b["close"]))
        else:
            break
    pullback_expires = _add_sessions(
        date_cls.fromisoformat(today), PULLBACK_WINDOW_SESSIONS)
    # Catalyst cap (rule 2026-12-28): an earnings trigger's conversion
    # never extends past its original expiry — that date is the session
    # before the print by construction, and buying the reaction
    # ungraded is exactly what it exists to prevent.
    catalyst = raw.get("catalyst") or {}
    if catalyst.get("kind") == "earnings" and expires:
        pullback_expires = min(pullback_expires,
                               date_cls.fromisoformat(expires))
    if pullback_expires.isoformat() < today:
        return None
    return {
        "converted_on": today,
        "original_expires": expires,
        "hold_high_close": round(max(run), 2),
        "pullback_expires": pullback_expires.isoformat(),
        "size_factor": CONVERTED_SIZE_FACTOR,
    }


def advance(today: str, bars_by_symbol: dict[str, list[dict]]
            ) -> tuple[list[str], list[str]]:
    """Persist gap-and-hold conversion state for armed pendings.

    Called by checkin.py --emit-watchlist before emitting (bars fetched
    by the caller; this stays network-free). Converts triggers that
    earned it, ratchets hold_high_close up while a converted trigger
    keeps closing higher above the reference close. Returns
    (notes, warnings). Never raises on a single bad file.
    """
    notes, warnings = [], []
    pendings, load_warns = load_pending()
    warnings.extend(load_warns)
    for raw in pendings:
        if raw.get("status") != "armed":
            continue
        sym = raw["ticker"]
        bars = bars_by_symbol.get(sym) or []
        if not bars:
            continue
        conv = _conversion(raw)
        try:
            if conv is None:
                new_conv = _conversion_check(raw, bars, today)
                if new_conv:
                    _persist_conversion(raw["_file"], new_conv)
                    capped = (new_conv["pullback_expires"]
                              <= new_conv.get("original_expires", ""))
                    notes.append(
                        f"{sym}: CONVERTED gap-and-hold — pullback entry "
                        f"armed at half size, >= {PULLBACK_PCT:.0f}% below "
                        f"hold high ${new_conv['hold_high_close']:.2f}, "
                        f"expires {new_conv['pullback_expires']}"
                        + (" (catalyst cap: no extension past the "
                           "original pre-print expiry, rule 2026-12-28)"
                           if capped else ""))
            else:
                # Ratchet the hold high while the hold continues. Never
                # on a dead trigger: after expiry the file is an audit
                # trail, and persisting a fresh hold high would dress a
                # post-print ruling up as a live pullback level.
                exp = str(raw.get("expires") or "")
                if exp and exp < today:
                    continue
                ref = float((raw.get("entry") or {})["reference_close"])
                done = [b for b in bars
                        if str(b.get("date", ""))[:10] < today
                        and str(b.get("date", ""))[:10]
                        > str(conv.get("converted_on", ""))]
                higher = [float(b["close"]) for b in done
                          if float(b["close"]) > ref]
                if higher and max(higher) > float(conv["hold_high_close"]):
                    conv = {**conv,
                            "hold_high_close": round(max(higher), 2)}
                    _persist_conversion(raw["_file"], conv)
                    notes.append(
                        f"{sym}: hold high ratcheted to "
                        f"${conv['hold_high_close']:.2f}")
        except Exception as e:  # noqa: BLE001 — never break the emitter
            warnings.append(f"{sym}: conversion advance failed ({e})")
    return notes, warnings


def _persist_conversion(filename: str, conv: dict) -> None:
    """Write entry.conversion + extended expires into a pending YAML.

    Line-based edit (no ruamel in the venv): pending files are audit
    trails with comments and decision logs, so never re-dump the whole
    document. Validates with yaml.safe_load before writing; raises on
    anything unexpected so advance() can warn instead of corrupting.
    """
    path = PENDING_DIR / filename
    text = path.read_text()
    block = (
        "  conversion:  # gap-and-hold (rule 2026-12-04), written by "
        "triggers.advance()\n"
        f"    converted_on: '{conv['converted_on']}'\n"
        f"    original_expires: '{conv.get('original_expires', '')}'\n"
        f"    hold_high_close: {float(conv['hold_high_close']):.2f}\n"
        f"    pullback_expires: '{conv['pullback_expires']}'\n"
        f"    size_factor: {float(conv['size_factor'])}"
    )
    if re.search(r"^  conversion:", text, re.M):
        text = re.sub(r"^  conversion:.*?(?=^  \w|^confirmation:|\Z)",
                      block + "\n", text, count=1, flags=re.M | re.S)
    else:
        # Insert at the end of the entry: block (before confirmation:).
        m = re.search(r"^confirmation:", text, re.M)
        if not m:
            raise ValueError("no confirmation: line to anchor conversion")
        text = text[:m.start()] + block + "\n" + text[m.start():]
    text, n = re.subn(r"^expires:.*$",
                      f"expires: '{conv['pullback_expires']}'",
                      text, count=1, flags=re.M)
    if n != 1:
        raise ValueError("expires: line not found exactly once")
    parsed = yaml.safe_load(text)
    got = (parsed.get("entry") or {}).get("conversion") or {}
    if str(got.get("converted_on")) != str(conv["converted_on"]):
        raise ValueError("conversion block did not round-trip")
    path.write_text(text)


def main() -> int:
    """Standalone: print the armed triggers that would emit right now."""
    import json
    trigs, warns = armed_triggers()
    for w in warns:
        print(f"WARNING: {w}", file=sys.stderr)
    print(json.dumps({"date": date_cls.today().isoformat(),
                      "armed": trigs}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
