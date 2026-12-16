#!/usr/bin/env python3
"""Headline poll: unexpected-catalyst detection for the book, 23/5.

Rule 2026-12-04 (proposed by Mu$e, approved by Sreejith); extended the
same day to the 23/5 night session (Sun 9 PM–Fri 8 PM ET, daily
8–9 PM pause — gate lives in the hook script), verify-and-queue
overnight (worker prompt: no orders 8 PM–7 AM ET). The circuit-watch
hook sees price, not cause; news breaking outside the morning session
(rating actions, regulatory decisions, rulings, activist stakes,
guidance changes, M&A, executive departures, short reports) used to
wait until the next morning. Standing example: S&P CreditWatch
Negative on NVDA, 2026-11-25, surfaced late. This module is the
cause-side twin of circuit-watch.

Universe: the same daily watchlist the morning session emits for
circuit-watch (~/hooks/state/watchlist.json: holdings levels + armed
trigger symbols), plus tickers on PENDING lines of the idea inbox when
present, plus WATCH_ONLY below — names ruled watch-only (not held, not
PENDING) whose dated tests still need cause coverage. Capped — small
universe by design.

Sources (all public, no keys; verified live from this VM 2026-12-04):
  1. SEC EDGAR submissions API per CIK: 8-K (with item numbers),
     SC 13D / SC 13D/A, and NT 10-Q / NT 10-K late-filing notices.
     Ticker->CIK via company_tickers.json,
     cached in the hook state dir, refreshed weekly.
  2. Yahoo Finance per-ticker headline RSS.
  3. Google News RSS search per ticker (last day).

Materiality is category/keyword based (see CATEGORIES). Routine analyst
price-target tweaks, listicles, options-chain spam, and generic market
wraps are explicitly rejected. 8-Ks always surface with their item
numbers — the woken agent judges.

Dedupe: persistent seen-store (headline hash / filing accession number)
in the hook state dir; each item wakes the agent once. Entries pruned
after 7 days. First run (no state file) seeds a baseline silently so
enabling the hook never spams yesterday's news. Only items published
within the last 72h can wake (covers a weekend gap).

Failure behavior: per-source failure streaks in a health file; a source
dead for ~a full session (>=20 consecutive failed polls) surfaces once
per day as a source_outage event. Failures never block other sources.
Streaks count actual polls only — this module is never invoked while
the hook's 23/5 gate is closed (daily 8–9 PM pause, Fri 8 PM–Sun 9 PM),
so the weekend pause cannot false-fire an outage; counting simply
resumes with the Sunday-night session.

Usage:
  headline_poll.py            # one poll; prints JSON events + meta lines
  headline_poll.py --dry-run  # same, but never writes state
  headline_poll.py --selftest # synthetic materiality filter checks

Exit code 0 always (events are data, not failure). Never places orders.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

HOME = Path.home()
STATE_DIR = HOME / "hooks" / "state"
WATCHLIST = STATE_DIR / "watchlist.json"
SEEN_PATH = STATE_DIR / "headline-watch-seen.json"
HEALTH_PATH = STATE_DIR / "headline-watch-health.json"
CIK_CACHE = STATE_DIR / "edgar-company-tickers.json"
IDEA_INBOX = (HOME / "workspace/goals/agentic-account-trading-operation"
              / "hidden_files/idea-inbox.md")

MAX_UNIVERSE = 12
# Watch-only names with a live dated test (added 2026-12-05): NVDA is
# PROCESSED watch-only in the idea inbox, so neither the watchlist nor
# the PENDING parse ever included it — the poll built after S&P's
# Nov 25 CreditWatch miss on NVDA was not actually watching NVDA, and
# Friday's NT 10-Q (material weaknesses, 10-Q due Dec 9 under the
# 12b-25 extension) surfaced outside the hook. Remove NVDA once the
# Dec 9 10-Q is judged and the stance is re-ruled, or when it becomes
# a holding / PENDING name (then it enters via those routes anyway).
WATCH_ONLY = ["NVDA"]
WAKE_WINDOW_HOURS = 72
SEEN_PRUNE_DAYS = 7
OUTAGE_STREAK = 20          # ~5h of 15-min polls ≈ a full session
EDGAR_UA = "MuSe trading research sreejithraman@gmail.com"
BROWSER_UA = "Mozilla/5.0"

# --- materiality filter -------------------------------------------------
# Category -> keyword patterns (case-insensitive, word-boundary-ish).
# Order matters only for which category label is reported.
CATEGORIES: list[tuple[str, list[str]]] = [
    ("rating_action", [
        r"creditwatch", r"credit watch", r"rating watch",
        r"\b(s&p|moody'?s|fitch)\b.*\b(downgrade|upgrade|outlook|watch|rating)",
        r"\b(downgrade|upgrade)s?\b.*\b(credit|debt|bond|issuer|rating)\b",
        r"\b(credit|issuer) rating\b", r"outlook (cut|raised|lowered|revised) to (negative|positive|stable)",
        r"placed on (negative|positive) (watch|outlook)",
    ]),
    ("fda_regulatory", [
        r"\bfda\b.*\b(approv|reject|complete response|crl|clearance|warning letter|holds?|delay)",
        r"complete response letter", r"\bpdufa\b", r"clinical hold",
        r"\b(sec|doj|ftc|cfpb|cftc|fcc)\b.*\b(investigat|charges?|probe|subpoena|enforcement|settlement|fine)",
        r"export (controls?|licen[cs]e).*\b(denied|revoked|tightened|ban)",
    ]),
    ("legal", [
        r"\b(lawsuit|sued|litigation|class action|verdict|ruling|injunction|settlement|subpoena|indict)",
        r"\bcourt\b.*\b(rules?|orders?|blocks?|upholds?|dismiss)",
        # DOJ/AG statements on criminal exposure are material even when
        # exculpatory (Blanche 2026-12-06: "no evidence Huang or Nvidia
        # broke laws" matched nothing, while unrelated legal/recall
        # headlines woke the first overnight poll).
        r"\b(doj|justice department|attorney general)\b.*\b(no evidence|evidence|investigat\w*|charges?|crime|criminal)",
        r"\bno evidence\b.*\b(crime|criminal|broke|violat\w*|wrongdoing)",
        r"\bbroke (the )?laws?\b",
    ]),
    ("mna", [
        r"\b(merger|acquisition|acquires?|acquiring|takeover|buyout|to buy|agrees to buy|deal to buy)\b",
        r"\b(bid|offer) (for|to acquire)\b", r"strategic (review|alternatives)",
    ]),
    ("activist_stake", [
        r"\bactivist\b", r"\b13d\b", r"takes? (a )?stake", r"stake in\b.*\b(activist|fund|capital)",
        r"pushes? for (sale|breakup|board|change)", r"board (seat|nominee|fight|proxy)",
    ]),
    ("guidance", [
        r"\b(raises?|cuts?|lowers?|withdraws?|suspends?|reaffirms?)\b[^.]{0,40}\b(guidance|outlook|forecast)\b",
        r"\b(guidance|outlook)\b[^.]{0,30}\b(raised|cut|lowered|withdrawn|above|below)\b",
        r"pre-?announces?", r"profit warning",
    ]),
    ("executive_departure", [
        r"\b(ceo|cfo|chief executive|chief financial|president|chairman)\b[^.]{0,40}\b(resign|depart|step|leave|oust|fired|retire|transition)",
        r"\b(resigns?|steps down|departure) of\b[^.]{0,30}\b(ceo|cfo|chief)",
    ]),
    # Product recalls only: bare "recall" matched testimony coverage
    # ("did not recall key details", NVDA 2026-12-05 dry run).
    ("recall_safety", [
        r"\bproduct recall\b", r"\brecall of\b",
        r"\b(recalls?|recalled|recalling)\b[^.]{0,40}\b(product|vehicle|drug|device|units?|models?|batter\w*|chips?|gpus?|cars?|trucks?)\b",
        r"safety (probe|investigation|halt)",
    ]),
    ("short_report", [
        r"short (seller|report|position)", r"\b(hindenburg|muddy waters|citron|spruce point)\b",
        r"accounting (fraud|irregularit|probe|restate)", r"restat(e|es|ement)\b.*\b(earnings|financial|results)",
    ]),
    ("major_contract", [
        r"\b(wins?|awarded|lands?|signs?)\b[^.]{0,40}\b(contract|deal|agreement)\b[^.]{0,40}\b(\$|billion|million|government|army|navy|pentagon)",
        r"government contract",
    ]),
    ("index_flow", [
        r"\b(added to|join(s|ing)?|removed from|dropped from)\b[^.]{0,30}\b(s&p|nasdaq-?100|dow jones|russell)",
        r"index (addition|deletion|rebalanc)",
    ]),
    ("offering_dilution", [
        r"\b(public offering|share offering|stock offering|secondary offering|follow-on offering|at-the-market offering|convertible notes? offering|debt offering)\b",
        r"\b(plans?|announces?|prices?)\b[^.]{0,30}\b(offering of|to sell .* shares)\b",
        r"dilutive",
    ]),
    ("bankruptcy_distress", [
        r"\bbankrupt", r"chapter 11", r"going concern", r"debt restructuring",
        r"miss(es|ed)? (a )?(debt|interest) payment",
    ]),
]

# Explicit noise: routine analyst tweaks, listicles, chain spam, wraps.
NOISE_PATTERNS = [
    r"price target", r"target (raised|cut|lowered|hiked|trimmed) to \$",
    r"options chain", r"call \(.*\) stock options", r"put \(.*\) stock options",
    r"interactive stock chart", r"stock price (down|up) [\d.]+%",
    r"could .* make you a millionaire", r"^prediction:",
    r"vs\.? .*: which .* (stock|buy)", r"smarter buy", r"better buy",
    r"fear gauge", r"what wall street", r"what investors need to know",
    r"here'?s what .* (says|means) for", r"should you buy", r"is .* a buy\?",
    r"reiterates? (buy|sell|hold|overweight|underweight|neutral)",
    r"maintains? (buy|sell|hold|overweight|underweight|neutral) rating",
    r"analyst (rating|ratings) (roundup|recap)", r"stocks? to (buy|watch) (now|today|this)",
    r"if you'?d invested", r"millionaire", r"could .* double in \d+ years",
    # Fund-flow listicles ("Ark is selling X and loading up on Y —
    # here's what to buy") matched mna's "to buy" (2026-12-05 dry run).
    r"here'?s what to buy", r"loading up on",
    # Fool-style buy listicles matched mna's "to buy" in the 2026-12-06
    # pre-open dry run ("1 Reason to Buy Visa Stock...", "Best Quantum
    # Computing Stock to Buy Before 2027"). Real M&A ("agrees to buy")
    # has no "reason"/"best ... stock" framing and still matches.
    r"^\d+ reasons? (to buy|why)\b", r"\bbest\b[^.]{0,60}\bstock to buy\b",
    r"\breasons? to buy\b[^.]{0,40}\bstock\b",
    # Same listicle shape without "stock": "The Best 3 ETFs to Buy for
    # 2027..." woke the first overnight poll (2026-12-06 21:13 ET) as
    # mna for both AVGO and NVDA via bare "to buy".
    r"\bbest\b[^.]{0,60}\bto buy\b",
    r"\b(etfs?|stocks?|funds?) to buy (for|before|in) \d{4}\b",
]

_COMPILED_CATS = [(name, [re.compile(p, re.I) for p in pats])
                  for name, pats in CATEGORIES]
_COMPILED_NOISE = [re.compile(p, re.I) for p in NOISE_PATTERNS]


def classify(title: str) -> str | None:
    """Return the materiality category for a headline, or None if noise."""
    t = title.strip()
    if not t:
        return None
    for pat in _COMPILED_NOISE:
        if pat.search(t):
            return None
    for name, pats in _COMPILED_CATS:
        for pat in pats:
            if pat.search(t):
                return name
    return None


# Generic company-name tokens that prove nothing about relevance.
_NAME_STOPWORDS = {
    "technologies", "technology", "holdings", "therapeutics",
    "pharmaceuticals", "incorporated", "corporation", "company",
    "group", "international", "systems", "solutions", "inc", "ltd",
    "corp", "plc", "the", "and",
}


def relevant(title: str, sym: str, company: str | None) -> bool:
    """True if the headline actually names this symbol/company.

    Per-symbol Yahoo/Google feeds return loosely related items: the
    first overnight poll (2026-12-06 21:13 ET) woke on a Porsche
    recall and an Australian SMSF court ruling, both tagged ADBE.
    A material category in the title is not enough — the title must
    name the ticker or a distinctive company-name token. Tradeoff:
    a material headline naming only an executive ("CEO steps down")
    with no company name is dropped; EDGAR still covers filings.
    """
    tokens = {sym.lower()}
    if company:
        for tok in re.findall(r"[A-Za-z][A-Za-z&'-]+", company):
            low = tok.lower().strip("'-")
            if len(low) >= 3 and low not in _NAME_STOPWORDS:
                tokens.add(low)
    title_tokens = {t.lower().strip("'-")
                    for t in re.findall(r"[A-Za-z][A-Za-z&'-]+", title)}
    return bool(tokens & title_tokens)


# --- fetching ------------------------------------------------------------
def fetch(url: str, ua: str = BROWSER_UA, timeout: int = 12) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def parse_rss(body: bytes) -> list[dict]:
    items = []
    root = ET.fromstring(body)
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        pub = (it.findtext("pubDate") or "").strip()
        ts = None
        if pub:
            try:
                ts = parsedate_to_datetime(pub)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=timezone.utc)
            except Exception:
                ts = None
        if title:
            items.append({"title": title, "link": link, "published": ts})
    return items


def yahoo_headlines(sym: str) -> list[dict]:
    url = ("https://feeds.finance.yahoo.com/rss/2.0/headline"
           f"?s={urllib.parse.quote(sym)}&region=US&lang=en-US")
    return parse_rss(fetch(url))


def google_headlines(sym: str, company: str | None) -> list[dict]:
    if company:
        company = re.sub(r",?\s+(Inc\.?|Ltd\.?|Corp\.?|Corporation|Company|"
                         r"Holdings|plc|LLC)$", "", company, flags=re.I)
    q = f'"{company}" stock' if company else f"{sym} stock"
    url = ("https://news.google.com/rss/search?q="
           + urllib.parse.quote(q + " when:1d")
           + "&hl=en-US&gl=US&ceid=US:en")
    return parse_rss(fetch(url))


def cik_map() -> dict[str, dict]:
    """ticker -> {cik, title}; cached weekly in the hook state dir."""
    try:
        if CIK_CACHE.exists() and time.time() - CIK_CACHE.stat().st_mtime < 7 * 86400:
            return json.loads(CIK_CACHE.read_text())
    except Exception:
        pass
    raw = json.loads(fetch("https://www.sec.gov/files/company_tickers.json",
                           ua=EDGAR_UA, timeout=20))
    out = {}
    for v in raw.values():
        out[v["ticker"].upper()] = {"cik": int(v["cik_str"]),
                                    "title": v["title"]}
    try:
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        CIK_CACHE.write_text(json.dumps(out))
    except Exception as e:
        print(f"cik cache write failed: {e}", file=sys.stderr)
    return out


def edgar_filings(sym: str, cik: int) -> list[dict]:
    url = f"https://data.sec.gov/submissions/CIK{cik:010d}.json"
    data = json.loads(fetch(url, ua=EDGAR_UA))
    rec = data.get("filings", {}).get("recent", {})
    forms = rec.get("form", [])
    out = []
    for i, form in enumerate(forms):
        # NT 10-Q / NT 10-K: a late-filing notice is itself a material
        # unexpected catalyst (NVDA's 2026-12-04 notice disclosed
        # material weaknesses) and must surface from EDGAR directly,
        # not wait for headline coverage of it.
        if form not in ("8-K", "SC 13D", "SC 13D/A", "NT 10-Q", "NT 10-K"):
            continue
        acc = rec["accessionNumber"][i]
        items = rec.get("items", [""] * len(forms))[i] or ""
        accepted = rec.get("acceptanceDateTime", [""] * len(forms))[i]
        ts = None
        try:
            ts = datetime.fromisoformat(accepted.replace("Z", "+00:00"))
        except Exception:
            pass
        doc = rec.get("primaryDocument", [""] * len(forms))[i]
        link = (f"https://www.sec.gov/Archives/edgar/data/{cik}/"
                f"{acc.replace('-', '')}/{doc}")
        label = form + (f" items {items}" if items else "")
        out.append({"title": f"{sym} files {label}",
                    "link": link, "published": ts,
                    "accession": acc, "form": form, "items": items})
    return out


# --- universe ------------------------------------------------------------
def universe() -> list[str]:
    syms: list[str] = []
    try:
        watch = json.loads(WATCHLIST.read_text())
        for lvl in watch.get("levels", []):
            if lvl["symbol"] not in syms:
                syms.append(lvl["symbol"])
        for trg in watch.get("triggers", []):
            if trg["symbol"] not in syms:
                syms.append(trg["symbol"])
    except Exception as e:
        print(f"watchlist unreadable: {e}", file=sys.stderr)
    # Idea-inbox PENDING names, only if trivially parseable.
    try:
        for line in IDEA_INBOX.read_text().splitlines():
            if "PENDING" in line:
                for tok in re.findall(r"\b[A-Z]{2,5}\b", line):
                    if tok not in syms and tok != "PENDING":
                        syms.append(tok)
    except Exception:
        pass
    for sym in WATCH_ONLY:
        if sym not in syms:
            syms.append(sym)
    return syms[:MAX_UNIVERSE]


# --- state ---------------------------------------------------------------
def load_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text())
    except Exception:
        return {}


def item_key(sym: str, item: dict) -> str:
    if item.get("accession"):
        return f"edgar:{item['accession']}"
    norm = re.sub(r"[^a-z0-9]+", " ", item["title"].lower()).strip()
    # Strip trailing " - Source Name" so the same story from Yahoo and
    # Google dedupes to one wake.
    norm = re.sub(r"\s+(yahoo finance|zacks investment research|marketbeat|"
                  r"reuters|bloomberg|cnbc|barron s|seeking alpha|"
                  r"investing com|benzinga|thestreet|motley fool)$", "", norm)
    return f"{sym}:" + hashlib.sha1(norm.encode()).hexdigest()[:16]


def poll(dry_run: bool = False) -> tuple[list[dict], dict]:
    now = datetime.now(timezone.utc)
    syms = universe()
    seen = load_json(SEEN_PATH)
    baseline = not SEEN_PATH.exists()
    health = load_json(HEALTH_PATH)
    streaks = health.get("fail_streaks", {})
    surfaced = health.get("outage_surfaced", {})   # source -> date iso
    today = now.date().isoformat()

    events: list[dict] = []
    stats = {"symbols": syms, "fetched": {}, "baseline": baseline}

    ciks: dict[str, dict] = {}
    try:
        ciks = cik_map()
    except Exception as e:
        print(f"edgar cik map failed: {e}", file=sys.stderr)

    sources = ["edgar", "yahoo", "google"]
    source_ok = {s: False for s in sources}
    source_tried = {s: False for s in sources}

    for sym in syms:
        company = (ciks.get(sym) or {}).get("title")
        batches: list[tuple[str, list[dict]]] = []

        cik = (ciks.get(sym) or {}).get("cik")
        if cik:
            source_tried["edgar"] = True
            try:
                batches.append(("edgar", edgar_filings(sym, cik)))
                source_ok["edgar"] = True
            except Exception as e:
                print(f"edgar fetch failed for {sym}: {e}", file=sys.stderr)
        for name, fn in (("yahoo", lambda: yahoo_headlines(sym)),
                         ("google", lambda: google_headlines(sym, company))):
            source_tried[name] = True
            try:
                batches.append((name, fn()))
                source_ok[name] = True
            except Exception as e:
                print(f"{name} fetch failed for {sym}: {e}", file=sys.stderr)

        for source, items in batches:
            stats["fetched"][source] = stats["fetched"].get(source, 0) + len(items)
            for item in items:
                key = item_key(sym, item)
                if key in seen:
                    continue
                # Record everything seen (material or not) so noise is
                # only classified once; prune handles growth.
                seen[key] = now.isoformat()
                if baseline:
                    continue
                ts = item.get("published")
                if ts is not None and now - ts > timedelta(hours=WAKE_WINDOW_HOURS):
                    continue
                if source == "edgar":
                    category = ("activist_stake" if "13D" in item["form"]
                                else "sec_filing_8k")
                else:
                    if not relevant(item["title"], sym, company):
                        continue
                    category = classify(item["title"])
                    if category is None:
                        continue
                events.append({
                    "symbol": sym,
                    "type": "headline",
                    "category": category,
                    "title": item["title"],
                    "source": source,
                    "link": item.get("link", ""),
                    "published": ts.isoformat() if ts else None,
                    **({"form": item["form"], "items": item["items"],
                        "accession": item["accession"]}
                       if source == "edgar" else {}),
                })

    # Source health: a source dead ~a full session surfaces once per day.
    for s in sources:
        if not source_tried[s]:
            continue
        if source_ok[s]:
            streaks[s] = 0
        else:
            streaks[s] = streaks.get(s, 0) + 1
            if streaks[s] >= OUTAGE_STREAK and surfaced.get(s) != today:
                surfaced[s] = today
                events.append({"symbol": None, "type": "source_outage",
                               "source": s, "fail_streak": streaks[s],
                               "title": f"headline source '{s}' has failed "
                                        f"{streaks[s]} consecutive polls"})
    stats["fail_streaks"] = streaks

    if not dry_run:
        cutoff = (now - timedelta(days=SEEN_PRUNE_DAYS)).isoformat()
        seen = {k: v for k, v in seen.items() if v >= cutoff}
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        SEEN_PATH.write_text(json.dumps(seen))
        health = {"fail_streaks": streaks, "outage_surfaced": surfaced,
                  "last_poll_utc": now.isoformat(), "symbols": syms}
        HEALTH_PATH.write_text(json.dumps(health))
    return events, stats


SELFTEST = [
    # (headline, expected category or None)
    ("S&P places Nvidia on CreditWatch Negative citing governance", "rating_action"),
    ("Moody's downgrades Grab Holdings credit rating to B1, outlook negative", "rating_action"),
    ("FDA issues complete response letter for Mineralys lorundrostat", "fda_regulatory"),
    ("SEC charges SoFi with misleading investors, investigation widened", "fda_regulatory"),
    ("Grab agrees to acquire Atome Financial in $4.5 billion deal", "mna"),
    ("Activist investor takes stake in SoFi, pushes for board seat", "activist_stake"),
    ("SoFi cuts full-year guidance, citing funding costs", "guidance"),
    ("Grab CEO steps down amid board dispute", "executive_departure"),
    ("Hindenburg Research publishes short report on SoFi", "short_report"),
    ("SoFi announces public offering of common stock", "offering_dilution"),
    ("Grab to be added to Nasdaq-100 index", "index_flow"),
    ("Class action lawsuit filed against SoFi over disclosures", "legal"),
    # noise that must be rejected
    ("Needham cuts SoFi price target to $28, still sees 66% upside", None),
    ("Analyst raises Grab price target to $5.50, reiterates buy", None),
    ("Could Investing $10,000 in SoFi Make You a Millionaire?", None),
    ("SoFi vs. Block: Which Fintech Stock Is the Smarter Buy Right Now?", None),
    ("SOFI Dec 2026 12.000 call (SOFI261204C00012000) interactive stock chart", None),
    ("VIX Today: What Wall Street's Fear Gauge Is Telling Investors", None),
    ("SoFi Technologies (NASDAQ:SOFI) Stock Price Down 2.2% - What's Next?", None),
    ("Prediction: SoFi Could Have a New Growth Engine by 2027", None),
    ("Why Is Grab (GRAB) Down 14.9% Since Last Earnings Report?", None),
    # 2026-12-05 dry-run false positives, now rejected; true recall kept
    ("Cathie Wood of Ark Invest Is Selling Nvidia and Loading Up on Crypto Stocks. Here's What to Buy Right Now.", None),
    ("Nvidia CEO Huang told House lawmakers he did not recall key Megaspeed details nearly 140 times", None),
    ("Nvidia recalls Blackwell GPU units over overheating reports", "recall_safety"),
    # 2026-12-06 pre-open dry-run listicles, now rejected; real "to buy"
    # M&A kept as the positive control.
    ("1 Reason to Buy Visa Stock as Holiday Shopping Hits a Record", None),
    ("1 Reason Alphabet Could Be the Best Quantum Computing Stock to Buy Before 2027", None),
    ("Broadcom agrees to buy VMware for $61 billion in cash and stock", "mna"),
    # 2026-12-06 first overnight poll: listicle noise + the material
    # headline the filter missed.
    ("The Best 3 ETFs to Buy for 2027 That Don't Lean on AI Stocks", None),
    ("Blanche says there is no evidence Huang or Nvidia broke laws as lawmakers continue to cast doubts over the company", "legal"),
]

# (title, symbol, company, expected relevant) — 2026-12-06 overnight
# false wakes were relevance failures, not category failures.
RELEVANCE_SELFTEST = [
    ("Porsche recalls Panamera and 911 models over airbag fault - Türkiye Today",
     "ADBE", "ADOBE INC.", False),
    ("Court ruling casts doubt on viability of EET election - SMSF Adviser",
     "ADBE", "ADOBE INC.", False),
    ("Adobe faces class action lawsuit over subscription fees",
     "ADBE", "ADOBE INC.", True),
    ("Class action lawsuit filed against SOFI over disclosures",
     "SOFI", "SoFi Technologies, Inc.", True),
    ("Nvidia recalls Blackwell GPU units over overheating reports",
     "NVDA", "NVIDIA CORP", True),
    ("Corcept receives complete response letter from FDA",
     "CORT", "CORCEPT THERAPEUTICS INC", True),
    ("Therapeutics company receives complete response letter from FDA",
     "CORT", "CORCEPT THERAPEUTICS INC", False),
]


def selftest() -> int:
    fails = 0
    for title, expected in SELFTEST:
        got = classify(title)
        ok = got == expected
        fails += 0 if ok else 1
        print(f"{'PASS' if ok else 'FAIL'}  expected={expected} got={got}  {title}")
    total = len(SELFTEST)
    for title, sym, company, expected in RELEVANCE_SELFTEST:
        got = relevant(title, sym, company)
        ok = got == expected
        fails += 0 if ok else 1
        total += 1
        print(f"{'PASS' if ok else 'FAIL'}  relevant expected={expected} got={got}  [{sym}] {title}")
    print(f"{total - fails}/{total} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    dry = "--dry-run" in sys.argv or os.environ.get("HATCH_HOOK_DRY_RUN") == "1"
    ev, meta = poll(dry_run=dry)
    print(json.dumps(ev))
    print(json.dumps(meta))
