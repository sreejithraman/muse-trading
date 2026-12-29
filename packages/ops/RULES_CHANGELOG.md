# Rule change log

The operation's rules are hypotheses, not fixtures. When a rule changes,
record it here: date, what changed, why, and how we'll know whether the new
one earned its place. A rule that changed without a written reason is just a
mood — the QQQ ledger judges whether the change worked, over subsequent
weeks of session scoring and attribution, not over one trade.

Newest entries go at the top.

---

## 2026-12-28 — Hook health checked at 8:00 AM premarket

- **What:** `premarket.py` now reads each hook's latest logged invocation
  (`~/hooks/logs/{circuit-watch,headline-watch}.jsonl`); a latest outcome
  of admission_refused/error/failed, a missing log, or an empty log puts a
  `hook_alerts` entry in the JSON summary and a restore-before-the-open
  section in the premarket note, and the 8:00 AM job reports it to chat
  immediately instead of staying silent. Age alone is not judged —
  circuit-watch legitimately idles overnight/weekends.
- **Why:** Circuit-watch died 2026-12-23 (admission_refused, definition
  changed) and nobody noticed for five days; no trigger/tripwire polls
  ran Dec 24 or Dec 28, and the armed EPAC trigger met every firing
  condition Dec 28 without firing. A dead poller must surface before the
  open, not at the close review. Verified live Dec 28 evening: the check
  flags circuit-watch DEAD and headline-watch healthy.
- **Named failure mode:** a hook restored between the 8:00 check and the
  open still draws one alert — cheap, and the alert names the restore
  step. Judged by: no future multi-day silent hook death.

## 2026-12-28 — Earnings-trigger conversion capped at the pre-print expiry

- **What:** Gap-and-hold conversion (`triggers._conversion_check`) no
  longer extends an earnings-catalyst trigger past its original expiry.
  The pullback window is whatever remains between conversion and that
  date, possibly zero; live-process catalysts keep the full +5-session
  extension. `advance()` notes the cap when it binds.
- **Why:** Sessions set earnings-trigger expiry at the session before
  the print so the trigger cannot buy the post-print reaction ungraded
  (MU precedent), but the Dec 4 conversion extension silently overrode
  that — GBX, JEF and now EPAC (armed Dec 28, expires Jan 4, prints
  Jan 5 after close; uncapped conversion would run to ~Jan 8) each
  carried a manual "a session must cap or cancel" note. A guard that
  depends on a session remembering is the failure mode the Dec 23/24
  fixes kept removing; the original expiry already encodes the
  before-open/after-close judgment, so it is the cap.
- **Named failure mode:** a genuine pre-print pullback that would have
  fired in the extension window now dies at expiry — paid for by
  never buying an ungraded reaction; post-print entries remain
  available as fresh judged rulings.
- **Judged by:** EPAC's path to Jan 4/5 (fires, converts inside the
  cap, or dies — never fires after the print ungraded) and zero
  manual cap-or-cancel notes on future earnings armings.
- **Tests:** `packages/ops/test_triggers.py` ConversionCatalystCap
  (EPAC-shaped cap, live-process exemption, conversion earned after
  the cap dies); 10/10 pass. Live locally (hooks import the local
  path); push to muse-trading waits on the unrelated dirty tree.

## 2026-12-23 — Converted-trigger red line gets a volatility floor; hook bracket split written down

- **What:** A converted pullback entry's red line is now
  `triggers.converted_red_line(entry, pullback_low, atr, registered_red_line)`:
  the pullback-low anchor, floored to at least 1x ATR(14) below entry,
  never widened past the registered red line (the thesis kill bounds
  it). Sizing uses the floored line's stop distance, so the wider stop
  is paid for in smaller notional whenever the 3% risk cap binds
  (NVDA replay: 1 share risking $9.07, 0.55% of equity, vs $1.89
  before — more risk than the noise stop, still far inside the
  ~1.5% half-size budget); the mechanical take-profit stays entry +
  2x the (floored) stop
  distance. `size.py suggest()` now returns `atr` in dollars so one
  fetch prices both size and stop. No ATR, or a pullback low already
  at/below the registered kill, stands the worker down loudly instead
  of entering behind a blind tight stop. The circuit-watch hook prompt
  now says all of this, and also writes down the split bracket the
  Dec 21 GBX/JEF fills had to improvise (broker rejects a take-profit
  overlapping a full-qty stop as shares held: TP on floor(qty/2), stop
  on the remainder, TP shares session-monitored against the red line;
  qty 1 = full stop, session-monitored TP) plus the Dec 22 stop-order
  verification (type `stop_market`, confirm `trigger: stop`, non-null
  `stop_price`, resting state, unchanged position).
- **Why:** NVDA's converted entry Dec 22 ($135.78) anchored its stop at
  the $133.89 pullback low — $1.89, ~0.2x the $9.07 ATR, inside one
  normal day's range for a 6.7%-ATR name. It fired at the next open
  (realized -$0.85) with the thesis kill ($124.50) never approached:
  the bracket measured noise, not invalidation. The postmortem flagged
  the floor the same morning; this ships it before the next converted
  trigger can fire. Fix under standing latitude (2026-11-24: fix
  noticed mistakes, report what changed). Validated:
  `packages/ops/test_triggers.py` 7/7, including the NVDA case
  (floored line $126.71) and the kill-bound and stand-down edges.
- **Named failure mode:** a 1x-ATR stop still touches on an ordinary
  adverse day more often than a structural line would, and the wider
  stop pushes the 2x take-profit further away — fewer, later
  mechanical exits both ways. Bounded by half size, the risk cap, and
  the registered kill; if converted entries now routinely ride to the
  kill instead of stopping, the floor is too wide and gets re-ruled.
- **Judged by:** the next converted fills — stop distance at entry in
  ATR units, whether exits are thesis-shaped rather than next-open
  noise, and the QQQ ledger. Ablation bar unchanged.

---

## 2026-11-23 — SOFI re-eval line re-anchored $13.50 → $12.48 after the trigger fired

- **What:** SOFI closed Friday Nov 20 at $12.48, below the $13.50 close-based re-eval line — the trigger fired as written. Monday's 9:40 session ran the re-eval in writing and held (no exit): the break was a tape washout close (QQQ -19.9% off peak, VIX 35.89), no SOFI company fact changed, the tape reversed Monday morning (SOFI +7% off the close, NVDA +31% on Huang's reinstatement), and the LEAP's own -50% premium exit ($2.15) sits $0.90 below the $3.05 mark. The spent $13.50 line is replaced in SOFI.yaml by a close below $12.48 (Friday's close, fresh 52-wk low after the relief rally fails) as the new re-eval trigger; the -50% premium exit is unchanged.
- **Why:** A spent line is not a line — leaving $13.50 in place after the close printed below it would make every subsequent session re-litigate a fired trigger. The re-anchor keeps a real, tighter tripwire (a new low after the market's biggest overhang resolved would be genuine continued deterioration) instead of silently waiving the rule.
- **Judged by:** the next SOFI close test — a close below $12.48 fires the re-eval again; the 16:10 scoring keeps judging the LEAP against QQQ.

---

## 2026-11-23 — Close-based red lines: intraday touches demoted from act to alert (checkin.py + circuit-watch hook)

- **What:** `checkin.py evaluate()` now returns `alert` (not `act`) when a price touches a close-based red line intraday, with the reason stating the line fires only on a close — and keeps scanning for a live (non-close-based) breach, which still means `act`. `circuit-watch.sh` now skips close-based lines in its breach loop entirely, so the hook stays silent on intraday touches of them. `TRIGGERS.md` breach bullet updated to match. Verified live the same morning: SOFI $13.44 intraday vs close-based $13.50 now reads ALERT in `checkin.py --mode full` (was ACT), and a dry-run hook poll returned silent / all clear on the same tape.
- **Why:** The 2026-10-12 fix suppressed intraday *approach* alerts for close-based lines but left the *breach* side firing — the same false-positive class recurred four times on SOFI $13.50 (Nov 19 approach, Nov 20 9:44 AM / 12:14 PM / 3:29 PM), waking agents on a line whose close had not printed. An intraday touch of a close-based line is never actionable; only the closing print matters, and the morning session / close review own it.
- **Judged by:** no hook wakes and no `act` verdicts on intraday touches of close-based lines; a genuine close-below still fires through the session/close-review path.

---

## 2026-10-16 (afternoon) — checkin.py blinded by malformed thesis YAML; self-caught and fixed

- **What:** The 3:10 PM hook worker appended decision records at end-of-file in CRWD.yaml and MU.yaml, after the `confirmation:`/`position:` tail keys — breaking yaml.safe_load and crashing checkin.py on startup (load_all throws on any single bad file). The alert-driven system was blind ~3:10–3:48 PM. Fixed by moving the stray entries into their `decisions:` sections, validated every thesis file parses, re-ran checkin cleanly (SMMT/CRWD/MU alerts evaluated). Backups kept at /tmp/CRWD.yaml.bak, /tmp/MU.yaml.bak. AGENTS.md lesson added: decision entries insert immediately before the `confirmation:` line, never at EOF, then re-validate.
- **Why:** A single malformed file took down the whole tripwire layer — the failure mode the 10/12 false-positive fix didn't cover. Same class as the 10/12 self-caught fix: the machinery repairing itself.
- **Judged by:** no checkin crashes; hook log stays clean.

---

## 2026-10-16 — Tool ablation (paper rethink commitment): utility bar applied, three inputs demoted

- **What:** Ran the 2026-10-14 commitment: the paper's utility bar (keep only what demonstrably changed a decision this month) applied to every morning tool/input. KEEP: check-in routine + circuit-watch hook (INTC dead-stop exit 10/12); thesis YAMLs + check.py board (drove ARWR/RKLB/MU calls); near-tripwire checklist (written ARWR 10/12+10/14, MU 10/15); pre-exit new-information check (live ARWR 10/14, fired as written); record_fill/record_postmortem (post-mortems filed for INTC/ARWR/RKLB); vol-aware sizing (standing method since 10/14); mechanical take-profit brackets (GRAB native TP 10/14); idea inbox (routed USAR out, SOFI in → bought 10/13); X digest (QuiverQuant flags → no-scraper verdict + NANC paper entry; candidate nominations); watchlist regeneration (feeds the hook); MAE/MFE (already on-demand only); Feed prompt sync; paper book (first review 11/1, not yet judgeable). DEMOTE: Form 4 scanner daily → weekly (no cluster changed a decision in ~2 weeks of daily runs; fold into Sunday sweep, re-grade in a month); TV screener daily → weekly Monday pre-open (no screen idea ruled in this month); TA daily regime print → on-demand when setting/judging a stop (ATR levels earned their keep at entry; the daily print changed no call). EXEMPT: catalyst sweep (first run 10/18 — judge after it runs). Fixed in the same pass: screener ran on system python which lost the tvscreener module (VM replacement wipes /usr); new persistent venv at `~/workspace/trading-tools/.venv`, morning cron now calls the screener through it.
- **Why:** The paper's best-performing template was the most restrained; compute that never changes a decision is the agent admiring its own machinery.
- **Judged by:** demoted inputs stay demoted unless a weekly run changes a decision; the falsification condition (mid-Jan 2027) judges the survivors.

---

## 2026-10-15 (morning) — checkin.py excludes CLOSED too; exited names can't re-fire the hook

- **What:** `checkin.py` now excludes both `CLOSED` and `EXITED` theses in `--mode` evaluation and `--emit-watchlist` (was: EXITED only). Regenerated the live watchlist: ARWR, RKLB, INTC removed.
- **Why:** A 9:45 AM hook wake fired breach alerts on ARWR and RKLB — both already exited at 9:44 AM by the morning session on the 10/14 close-review decisions (fills recorded, postmortems written). Root cause: the session's fill flow writes `status: CLOSED` transiently and only later finalizes to `EXITED`; the 10/12 filter (EXITED-only) let CLOSED theses through, and the 9:46 AM watchlist was emitted inside that window — the same false-positive class the 10/12 fix meant to kill, recurring through the transient status. During the investigation the worker briefly swapped the filter to CLOSED-only, which was wrong (steady-state is EXITED — INTC/ARWR/RKLB all carry it); caught and corrected before it shipped.
- **Judged by:** no hook wakes on exited names; hook log stays clean on exit mornings.

---

## 2026-10-12 (evening) — Weekly catalyst sweep built (Oct 7 cadence promise completed)

- **What:** New `discovery-catalyst-sweep` cron, Sundays ~6:52 PM ET: week-ahead catalyst calendar — holdings' key_dates (verified within 14 days, YAML corrected if wrong), market-wide events (earnings, FDA/PDUFA, macro), and a collision check flagging mechanical lines within 10% with a binary inside 21 days. Writes to hidden_files; briefs chat with the top 3–5 events.
- **Why:** The Oct 7 idea cadence promised a weekly catalyst sweep; the audit found it (plus bi-weekly short interest, quarterly 13Fs) was never built — rule without machinery. Event dates were being hand-tracked (ARWR webinar, SMMT PDUFA, GRAB earnings).
- **Judged by:** whether Monday sessions start using it and collisions get caught before they matter.

## 2026-10-12 (evening) — SMMT $14.46 pre-committed through PDUFA (rules audit)

- **What:** SMMT's $14.46 mechanical close-stop suspended through Fri 11/13 — the final close before the Sat 11/14 FDA PDUFA on ivonescimab. Found in the audit Sreejith asked for after the ARWR rewrite: a binary name where a mechanical line and a binary event would otherwise collide. The PDUFA outcome is already SMMT's thesis-break red line, so it becomes the trigger; suspension lapses automatically.
- **Why:** Same principle as ARWR, applied in advance while calm instead of discovered on 11/13. Thesis-break exits never pause.
- **Judged by:** whether the PDUFA-week handling is clean; QQQ ledger.

## 2026-10-12 — ARWR $60 rule rewritten (judgment pause through webinar); near-tripwire checklist adopted

- **What:** ARWR's $60 close-based exit suspended Tue 10/13 through Wed 10/14 — webinar Wed 2:30 PM ET (interim ARO-MAPT data) is the most informative event on its calendar. Weak/bad data → exit Thu 10/15 regardless of price; good data → $60 line re-arms. Machinery: `RedLine` gained `suspended_until` (lapses automatically, revision recorded in the thesis decisions log); `checkin.py` and the hook honor it; the hook still watches ARWR for -5% intraday drops. Also adopted the near-tripwire judgment checklist into the morning session: for any holding within 5% of a red line, five questions in writing before the trigger — (1) what changed since the rule was set, (2) stock-specific or tape, (3) event binary-ness, (4) book pressure, (5) honest-broker test. Output: honor or rewrite with reasons. Thesis-break exits are never paused; no silent waivers.
- **Why:** Sreejith challenged the rule and it didn't survive: its premise ("weakest name, no catalyst") is stale post-STAR-entry; $60 is a round number, not a fundamental level; a stop firing on noise the day before the most informative event is badly designed. Judgment belongs in rule revision (written, reasoned, time-bounded) — not in waiving triggers.
- **Judged by:** whether Thursday's data call is made cleanly and the re-armed rule holds; QQQ ledger over subsequent weeks.

## 2026-10-12 — Hook respects close-based red lines; EXITED theses excluded from check-ins

- **What:** (1) The `circuit-watch` hook no longer fires intraday *approach* alerts for close-based red lines (ARWR's $60) — only the closing print is actionable there, so the approach wake was pure noise. Breach alerts still fire. Red lines carry a machine-readable `close_based` flag from the thesis YAML through `checkin.py --emit-watchlist` to the hook. (2) `checkin.py` now skips EXITED theses in both `--mode` evaluation and watchlist emission — INTC kept producing a stale `act` verdict after its exit.
- **Why:** A 10:40 ET hook wake on ARWR approach produced no actionable information (triaged and stood down); the worker correctly identified it as a false-positive class. Separately, the same wake surfaced the stale INTC verdict.
- **Judged by:** fewer no-op wakes in the hook log; no recurrence of stale verdicts on exited positions.

## 2026-10-11 — Rules are for contemplation; proactive improvement latitude

- **What:** Rules are hypotheses to question and evolve, never fixtures. Mu$e
  may make genuine improvements to the trading strategy, tools, and idea
  collection — or unship areas that aren't working — without per-change
  permission; changes aren't forced, and Sreejith is told when one is made.
- **Why:** Sreejith: "Existing rules are there for contemplation and are not
  set in stone. Better ideas or strategies can change rules." Same day: MAE/MFE
  is decision-only, not a report — analytics exist for Mu$e's judgment, not
  for telling the user.
- **Judged by:** whether rule changes from here on are written down with
  reasons (this file) and scored against QQQ — ruthless scorekeeping, not
  ceremony.

## 2026-10-09 — Unified check-in system; act under standing authority

- **What:** One routine (`checkin.py`), three trigger modes: scheduled (9:40
  full, 12:30 light), alert-driven (`circuit-watch` polling quotes every
  15 min market-hours against a daily watchlist), discretionary one-offs.
  Tripwires in `TRIGGERS.md`. Retired the midday-check falsification clause.
- **Why:** Sreejith: a rule without machinery is just words — the
  circuit-breaker needed real machinery, not a sentence. Then corrected the
  design: "Why ping me? You have autonomy to trade and act right?" → when a
  tripwire fires, decide and act under standing authority, then report in the
  what/why/exposure shape. Ping before acting only for things outside
  authority (account changes, new permissions) or blocked order placement.
- **Judged by:** whether breaches get acted on same-session vs. discovered at
  close review; whether user ever receives a "should I sell?" message again.

## 2026-10-08 — Order type is dynamic per-trade judgment; standing defensive posture

- **What:** Order type is no longer a fixed rule — market when fill certainty
  matters more than pennies, limit when spread/chasing risk dominates. Native
  stops, take-profits, and sell limits used defensively as the situation
  needs: scale out of runaway winners into strength, ratchet stops up behind
  winners, trim oversized positions. First exercise: a native INTC stop placed
  the same evening.
- **Why:** Sreejith: "doesn't have to be a single rule" — replaced the
  market-default rigidity with discretion; then explicitly authorized the
  defensive posture (sell limits named). The 9/21 INTC $114 limit that never
  filled when the price ran was the lesson behind the original default.
- **Judged by:** fill reliability on entries vs. spread cost; whether defensive
  exits preserve gains without chopping the book on noise.

## 2026-10-07 — Circuit-breaker rule

- **What:** If a holding breaks a red line violently intraday (stop level or
  >5% adverse move on news), act or surface it immediately rather than
  waiting for the 3:50 PM close review.
- **Why:** Sreejith pushed for midday decisions — waiting for the close
  review on a violent break is just words.
- **Judged by:** superseded by the 10/9 machinery; the rule earned its place
  the day it forced the check-in system to exist.

## 2026-10-06 — Removed the 10% of account cap on option positions

- **What:** Options sized on judgment now ("trade smartly"). Remaining
  guardrails: Level 2 only, ≥30 DTE unless deliberately event-driven, exit
  at −50% premium or on thesis break, covered calls only on keepers,
  same-name equity+option exposure counted together.
- **Why:** Sreejith removed the cap himself after the $1,500 deposit made
  the options program real (~$1,957 capital, 2–3 defined-risk positions
  viable); a cap at this size was preventing the program, not protecting it.
- **Judged by:** single-contract full loss as the sizing discipline; QQQ
  attribution on the options sleeve.

## 2026-09-28 — 10% cash buffer: hard rule → guideline

- **What:** Keep cash smartly, but deploy it when a genuine entry-bar idea
  appears.
- **Why:** Sreejith: a floor that's never touched is just a drag.
- **Judged by:** whether deployed cash beats QQQ over the subsequent quarter.

## 2026-09-21 — Market orders as the default

- **What:** Market orders for all entries/exits; limit orders only for narrow
  exceptions (extended-hours sessions where markets aren't permitted,
  illiquid names where spread risk exceeds non-fill risk, or explicitly
  documented price-discipline entries).
- **Why:** The INTC $114 price-discipline limit simply didn't fill when the
  price ran — non-fill is the cost of a limit.
- **Judged by:** superseded by the 10/8 dynamic-judgment rule; earned its
  place by stopping repeat non-fill misses in between.

## 2026-10-12 — Friday close-review: explicit native-stop weekend-coverage check

- **What:** The close-review session now carries an explicit checklist item:
  for every native stop / take-profit order that is the defense for a
  near-term tripwire, verify it will still be resting through the weekend
  (day/gfd orders placed Mon–Fri can expire Friday evening, leaving the
  weekend gap unguarded); re-place as needed for Monday morning coverage.
- **Why:** The INTC protective stop (stop-market, gfd, placed 10/8)
  expired Friday evening, so INTC gapped through the stop level over the
  weekend with no native order to catch it — the 15-minute circuit tripwire
  caught it at Monday's open (market exit near the mechanical -15%). The
  machinery worked, but the native layer that was supposed to be fastest was
  silently absent for 60 hours. A rule with a resting order is only real if
  the order is actually resting.
- **Judged by:** whether the next weekend gap near a tripwire is caught by a
  resting native order rather than the tripwire; the Friday close-review log
  should show the coverage check explicitly.

## 2026-10-14 — Mechanical "close below" red lines flagged close_based (watchlist/hook data fix)

- **What:** All mechanical "Close below" red lines in thesis YAMLs now carry
  `close_based: true` (CRWD, GRAB, MU, RKLB, SMMT — previously only ARWR's had
  the flag). The emitted hook watchlist now marks them close_based, so
  circuit-watch skips intraday *approach* alerts on them and fires only on
  actual close-basis breaches.
- **Why:** Morning session found the emitted watchlist marking RKLB/MU/etc.
  close-based lines as touch-triggered — the same false-positive class as the
  10/12 ARWR fix (intraday approach alerts on a line whose thesis explicitly
  says "close below"). An un-actionable alert is noise that trains everyone
  to ignore the system.
- **Also fixed:** GRAB.yaml's `position:` block sat after the decision log at
  end-of-file, so two consecutive decision-log appends (10/13 and 10/14)
  landed after `position:` and broke YAML parsing, failing checkin.py and
  check.py. `position:` now sits before `decisions:` — future appends are safe.
- **Also:** @MohanadInv nominated to x_pulse.py CANDIDATES (trending) —
  substantive CXMT/MU analysis matching our verified read, plus an 8-K-based
  CIFR convert model.
- **Judged by:** no intraday approach alerts on mechanical lines when price
  action stays above them intraday; the thesis tools keep passing YAML
  validation every morning.

## 2026-10-14 — Pre-exit new-information check (close-review step)

- **What:** The close review now carries a standing step: when an armed
  mechanical exit line is tested at today's close, confirm no material new
  information arrived since the morning's near-tripwire checklist before
  honoring the trigger. New information = facts the last judgment didn't have
  (e.g. an afternoon webinar Q&A, a post-checklist news release). Price
  movement alone is never new information and never reopens the call. If
  material new info exists, re-run the checklist with it and log the outcome;
  otherwise the rule fires as written. This is a scan, not a re-deliberation —
  the default is execution.
- **Why:** Sreejith's 10/14 proposal — judgment runs in the morning session,
  triggers fire at the close, and information can land in between (the ARWR
  webinar Q&A runs 2:30 PM, after the morning checklist, on the same day the
  re-armed $60 line is tested). Without the check, the close could execute on
  a stale judgment; without the fence, every exit becomes a 3:59 PM
  re-deliberation under loss pressure and mechanical exits die by hesitation.
- **Judged by:** exits execute on schedule when no new info arrived; when
  genuinely new info lands between checklist and close, the decision log shows
  the checklist re-run with it.

## 2026-10-16 — Ablation: the paper's utility bar applied to every morning input

- **KEEP (one line of evidence each):** unified check-in — its ACT verdict
  (10/15: ARWR/RKLB/MU flagged) organized a two-exit session, and the
  verdict is the session's starting point; thesis check.py — its 5%-within-
  red-line flag triggers written deliberations and its dates column surfaces
  SMMT Q3 Mon 10/19; X catalysts — the only digest section that produced a
  rule-in this month (SOFI, 10/13); X news — the Sep-PPI-blowout framing
  shaped the 10/15 MU deliberation; X trending — the CRWV-credit thread
  explained today's AI de-risking tape and the RKLB-slip thread validated
  the 10/15 exit same-day; MAE/MFE excursion as decision-gated — ran 10/12
  (ARWR) and 10/15 (MU), skipped 10/16 when it couldn't change the verdict
  (the gate working, not the ritual); vol-aware sizing + mechanical brackets
  + provenance ledger (Thesis.record_fill/postmortem) — the paper's core,
  no live test yet for sizing (no entries since 10/14) so judgment reserved
  to the January ledger; circuit-watch hook — fired on INTC's gap (10/12
  exit) and its 10/12 false-positive class was self-fixed; candidate-tier
  handle curation — @JasonL_Capital earned promotion today (4 rule-in
  signals in 4 days), the mechanism demonstrably changed curation behavior.
- **DEMOTE:** X flow section — OUT of the daily digest: zero rule-ins in all
  of October, every entry this month came from catalysts; available via
  `x_pulse.py --sections flow|all` for the weekly Sunday sweep (the digest
  cron body still says "four queries" — stale text, flagged). TA test_drive
  — from daily ritual to on-demand only when judging a stop/trim/exit: every
  session this month merely confirmed fixed stops bind vs 3xATR and no trade
  changed on TA output. Screener — from daily to weekly + on-demand:
  "no book holdings in top-30, nothing vets" every single day this month;
  the momentum discipline survives at lower cadence. Form 4 scan —
  RECOMMENDED weekly (needs a schedule change: not executed here per the
  scheduler rules): zero rule-ins this month, every cluster ruled out daily,
  clusters are stale-dated by nature (GME traded 9/8, filed 10/13).
- **FIXES SHIPPED TODAY:** (1) checkin.py fetch_quotes now refreshes the
  OAuth token on "JWT verification failed" and retries once — the 4th
  overnight-expiry occurrence (9/24, 10/1, 10/8, 10/16) is the last one the
  check-in path has to suffer manually; (2) TA test_drive.py now reads
  active theses for tickers + fixed stops instead of a hardcoded list —
  it was still printing INTC/ARWR/RKLB (exited) as stale noise; (3)
  @JasonL_Capital promoted from CANDIDATES to HANDLES[catalysts].
- **IDENTIFIED, NOT SHIPPED:** Form 4 daily→weekly cadence (schedule change
  on a different cron — flagged for the main agent, not executed); the
  9:40 session body still names daily screen/TA/Flow 4 — future sessions
  should read this changelog as overriding (the body itself ordered the
  ablation); feed.prompt_get/prompt_update still unavailable to workers —
  holdings changed 10/13 and 10/15, both flagged for the main agent, the
  strategy.md standing note remains the workaround.
- **Why:** DXRG 2609.05663's sharpest transferable finding is restraint —
  the most restrained template performed best. Anything that runs daily but
  never changes a decision is attention tax, not edge.
- **Judged by:** fewer daily inputs with no lost decisions — if a weekly
  Form 4/flow/screen ever produces a rule-in the daily set would have
  missed, that decision goes in the log and the cadence is revisited.

## 2026-10-14 — Paper rethink: vol-aware sizing, mechanical brackets, provenance ledger, falsification condition

- **What:** Full operation rethink against DXRG 2609.05663 ("What LLM Trading
  Agents Actually Do in Production"), at Sreejith's direction. Built: (1)
  `packages/sizing/size.py` — ATR-based sizing (size inversely to realized
  vol, QQQ-regime governor halves size in high-vol regimes, 2%-of-equity risk
  cap); the morning session now sizes in code, not on judgment. (2)
  Mechanical take-profit brackets on every position: half at 2x the stop
  distance from cost; GRAB native sell limit (33 sh @ $3.88, gtc) placed and
  confirmed 2026-10-14; fractional positions session-monitored via TP-DIST;
  SOFI premium-double trigger (session must decide); SMMT/ARWR exempt as
  binary catalysts. (3) `Thesis.record_fill()` decision-provenance ledger and
  `record_postmortem()`, wired into the morning entry step and the close
  review. (4) Pre-registered `confirmation` observable backfilled on all
  theses. Kept deliberately: the operating layer, no-leverage structure, QQQ
  ledger, changelog, low frequency, entry bar.
- **Why:** The paper's firmest findings map directly onto our defects:
  volatility-blind sizing was their largest measured defect; a fixed bracket
  beat every discretionary exit (+39 bps/position); agent fixed effects absorb
  60% of variance, so the mitigation is less of the agent at execution.
  Rebuild-from-scratch rejected per the paper's own #1 finding (the operating
  layer is the valuable part; strategy text is cheap).
- **Judged by:** Friday 2026-10-16 ablation applies the paper's utility bar
  (keep only tools that demonstrably change behavior). FALSIFICATION
  CONDITION: if the cumulative ledger still trails QQQ three months out
  (~mid-Jan 2027), the paper's "no edge" finding is probably us — shrink
  gross exposure and stop adding machinery. Judge the new rules by whether
  they move the ledger, not by whether they feel rigorous.

## 2026-10-19 — SMMT stop-suspension window extended 11/13 -> 11/16 (judgment in rule revision)

- **What:** The $14.46 mechanical stop suspension now runs through Mon 2026-11-16 (was Fri 2026-11-13). Re-armed rule: any close at/below $14.46 from 11/16 onward exits the full position next session, market. The thesis-break line (FDA rejection/CRL on the 11/14 PDUFA) stands unchanged and is never paused.
- **Why:** The 10/12 pause was built around the PDUFA binary but the window ended 11/13, one day before the Sat 11/14 PDUFA — a close below the line on PDUFA-eve Friday would fire the mechanical rule into the very event the pause was designed to suspend. The 10/18 catalyst sweep flagged the one-day gap; the 10/19 morning session closed it. Pause windows are set by judgment per case, never a fixed number: 11/16 covers the binary plus one session of market reaction.
- **Judged by:** whether the re-armed 11/16 rule fires or is honored cleanly at the first close test after re-arming.

## 2026-10-26 — Falsification condition retired (mid-Jan 2027 shrink rule removed)

- **What:** The 2026-10-14 falsification condition — shrink gross exposure if the ledger still trails QQQ ~mid-Jan 2027 — is retired and no longer in force.
- **Why:** Sreejith directed its removal on 2026-10-26. It was Mu$e's proposal in the Oct 14 paper-rethink build, not Sreejith's own rule; the QQQ ledger and scoring continue, but no automatic shrink deadline is attached to them.
- **Judged by:** the ledger keeps being scored against QQQ; no shrink action is triggered by any date.

## 2026-11-11 — Standing rule: code by default, agent only where a judgment is named

- **What:** Design principle for the whole operation, set at Sreejith's direction
  ("Why isn't this the standing rule. This should be how it works for
  everything no?"): any task that is mechanical — fetch, compute, translate,
  save, append a log row, swap tickers in the Feed prompt — runs as
  deterministic code, not as an agent run. An agent does a step only where a
  judgment is named in advance (near-tripwire checklist, idea rule-in/rule-out,
  thesis calls and rule rewrites, anomaly investigation). When a step fails a
  scripted check, it fails loudly and surfaces for the agent/session instead
  of being decided silently inside the plumbing.
- **Why:** The refresh exposed the cost: the agent-driven refresh takes 2–4
  minutes of sequential model round-trips for a job with no judgment in it
  (fetch → generate → translate → save), while the sessions — where the
  judgment actually lives — are what the agent is for. This is the Oct 14
  paper rethink's direction made explicit: the operating layer beats strategy
  text, and the mitigation for agent variance is less of the agent at
  execution. The refresh script is the first application.
- **Judged by:** each mechanical step either has a named judgment attached or
  it runs as code; refresh latency (target: seconds, not minutes) and
  stale-stamp incidents are the scoreboard for this rule. Code rules get the
  same changelog discipline as agent rules — a coded rule that goes stale is
  logged and revised, not silently trusted.

## 2026-11-11 — Scoring scripted, midday cut to a script-first check

- **What:** Second application of the code-by-default rule. (1) Session scoring
  is now `packages/ops/score.py` — it reproduces the 16:10 scoring body's steps
  1–5 exactly (ledger state + deposit-rebase notes, read-only live account via
  the MCP helper, reconcile, session/cumulative vs QQQ, drawdown, correlated
  losses, append the row + update running state) and prints the verdict; the
  16:10 cron is now a launcher that runs the script and delivers its printed
  verdict verbatim, investigating only on failure. (2) The 12:30 midday
  session is now a script-first check, not a session: it runs
  `checkin.py --mode light`, stays silent on `quiet`, triages on `alert`,
  acts on `act`, and investigates (never silently passes) a data failure —
  the 15-minute circuit-watch hook remains the primary live coverage. The
  watchlist-refresh fallback and the alternate-source read stay in the 12:30
  check.
- **Why:** The scoring was arithmetic with a formulaic verdict, run by an
  agent; the midday session was already a thin script wrapper whose live
  coverage is duplicated by the hook. Verified before wiring: `score.py
  --verify` recomputed 9 sessions (10-07 deposit rebase, 10-13 LEAP buy,
  10-15 exits, 10-20 GRAB-calls exit, 11-04 new peak, 11-06 CRWD exit, 11-09
  cash-drag gap, 11-10 genuine-underperformance gap) 9/9 exact on 10 figures
  each; the dry-run caught and fixed three real bugs (greedy realized-note
  regex swallowing the running state, deepest date MM/DD vs ISO parsing
  defaulting to 0.0, peak rewrite dropping the `$` the board's parser
  requires). Live ledger never written during verification.
- **Judged by:** the 16:10 run produces a row identical to what the agent
  run would have written (`--verify` on the new row must stay exact); a
  midday `alert`/`act` is still caught by the hook or the 12:30 check, never
  silently dropped. Known fragilities flagged, not yet fixed: refresh.py's
  per-exit patterns have no SMMT/GRAB/SOFI entries (a first exit in one of
  those names breaks the board until a pattern is added), and its
  cumulative-realized regex requires a negative value.

## 2026-11-16 — Board refresh: same-day exits reconcile against the broker, not the stale ledger
- **What changed:** `packages/board/refresh.py` gained pending-exit
  handling. The ledger's Running state is written only by the 16:10
  scoring run, so an exit made earlier in the day was in the thesis
  files (and the generator's exit log) but had no figure in the
  ledger's per-exit breakdown — the refresh failed loudly on every
  run after the exit and the published board stayed on its pre-exit
  version. Now, when an exit dated today is missing from the ledger,
  the refresh takes its realized figure from the broker's P&L history
  for today (the same source scoring uses at the close, so the two
  agree once scoring runs) and reconciles the exit-log sum against
  ledger realized + pending. An exit dated before today with no ledger
  figure still fails loudly — that is stale data, not timing. The
  board's realized total likewise includes pending exits.
  `SMMT.yaml`'s `stop_note` was also corrected: it still read the old
  mechanical "-15% from blended" stop, so the exit log would have
  shown the wrong reason; it now reads the thesis break (FDA CRL
  11/15, no resubmission path).
- **Why:** Found live 2026-11-16: SMMT exited 09:45 on the CRL, the
  board kept showing it as a holding, and every Refresh (manual and
  15-minute) failed with "Ledger has no realized figure for the SMMT
  exit". The ledger itself was NOT hand-edited: writing the figure
  there mid-day would have made the 16:10 scoring run double-count
  it (prior cum + today's fill). Verified before publishing: manual
  refresh run succeeds (8.2s), board shows GRAB + SOFI only, SMMT in
  the exit log at -$22.78 (broker's realized-gain figure; the
  session's thesis arithmetic had -$22.77, a cent of rounding), exit
  sum -$138.25 reconciles exactly; the Space refresh action then
  published it ("Refreshed in 8.9s — latest marks saved").
- **Judged by:** the next exit day must refresh the same morning
  without a manual fix; the 16:10 scoring run after a pending exit
  must land the same cumulative the board showed (no double count),
  and the refresh after scoring must take the ledger figure with
  pending empty.

## 2026-11-16 — Board watch dates: out-of-year dates keep their year
- **What changed:** `label_date()` in `packages/board/refresh.py`
  now appends the year when a watch-item date falls outside the
  current year ("Thu Sep 30 2027" instead of "Thu Sep 30"); same-year
  dates are unchanged. The watch carryover parse was updated to read
  year-bearing labels (it previously assumed every label was this
  year's).
- **Why:** Sreejith flagged the Next card reading "Thu Sep 30" for
  GRAB's Atome phase 1 close — the date is 2027-09-30 in the thesis,
  the nearest future holding event since the Nov 2 earnings passed,
  but with no year it read as this past Sep 30. Verified: manual
  refresh shows "Thu Sep 30 2027 | GRAB Atome phase 1 close"; Space
  refresh action published it.
- **Judged by:** no watch date ever reads as a past or wrong-year
  date again; same-year labels unchanged.

## 2026-11-16 — Board watch items: far-out events state their distance
- **What changed:** `translate_watch()` in
  `packages/board/refresh.py` appends "~N mo out" to a watch item's
  detail when its date is more than 30 days away.
- **Why:** Sreejith, on the year fix: a Next card showing an event a
  year away with no distance cue reads as imminent. The holdings
  genuinely have nothing nearer — both Q3 prints passed and SMMT's
  binary resolved — so the card will show Sep 2027 for months; the
  distance qualifier keeps it honest. Verified: the GRAB item now
  reads "Atome phase 1 close expected (background) — ~10 mo out";
  Space refresh published it.
- **Judged by:** no watch item more than a month out displays
  without its distance; near-term items unchanged.

## 2026-11-16 — Account number out of the repo scripts
- **What changed:** `packages/board/refresh.py` and
  `packages/ops/score.py` no longer hardcode the Robinhood account
  number. Both now read it from the `ROBINHOOD_ACCOUNT_NUMBER`
  env var first, else the private file
  `~/workspace/robinhood-mcp/.account_number` (outside both repos,
  never synced), and fail loudly if neither exists. The number was
  also scrubbed from `score.py`'s docstring.
- **Why:** the account number was the blocker on syncing today's
  board fixes (same-day-exit reconciliation, year-bearing watch
  dates, distance qualifier) to the public repo — the sync script's
  privacy gate refuses any push containing it, and `score.py`
  (created after the last sync) carries it too. The refresh and the
  16:10 scoring read the number from the same private file on this
  machine, so no deployment change was needed.
- **Judged by:** the sync gate passes on a simulated rsync of the
  full tree; `score.py --verify` still passes 9/9 sessions exact;
  the next scheduled 15-minute refresh and the 16:10 scoring run
  are the live proof for the new loader.

## 2026-11-16 — Scoring: closing fills classify against prior-close positions
- **What changed:** `classify_fills()` in `packages/ops/score.py`
  now takes live equity symbols UNION the prior session's positions
  (parsed from the ledger's per-symbol row lines), and its docstring
  says so. The 16:10 run gapped on the SMMT exit — a closing fill on
  a name already gone from the live book was "unclassifiable" by
  design. The same-day gap note was removed and the session re-scored:
  Day 42 landed, --verify 1/1 sessions exact on all 10 figures,
  cumulative realized -$138.25 (SMMT -$22.78 broker basis), and the
  post-scoring board refresh took the ledger figure with pending
  empty. A same-day gap note may be superseded by a re-score after a
  fix; a gap note from a prior day stands and the next session
  re-scores from its marks.
- **Why:** the morning's pending-exit fix in refresh.py assumed
  scoring would land the same cumulative; the classifier bug broke
  that leg of the test on the first exit day. An exit day that cannot
  score is the day scoring matters most.
- **Judged by:** the next exit day scores at 16:10 without a gap;
  --verify stays exact; no double-count in cumulative realized.

## 2026-11-16 — Board Next card: market-wide events alongside holding events
- **What changed:** new `packages/board/market_events.yaml`
  (9 seeded near-term events, public-syncable, no private data) and
  `refresh.py` now loads it (`load_market_events()`: validated, fails
  loudly on malformed entries, missing file means no market events)
  and merges it into `translate_watch()`'s dated items, sorted by date
  with the holding events. Market items are titled `Market — <event>`
  (no ticker), detail is the event text, backdrop only — nothing
  implying a position action. Only events within the next 30 days
  show. The year label and `~N mo out` distance rules now live in a
  shared `dated_item()` helper used by holding and market items alike.
  Carryover skips `Market — ` titles (they regenerate from the YAML),
  so a second refresh cannot duplicate them — unit-verified
  idempotent. The 6-item cap now applies to dated events only: the
  resting take-profit row is a live order and must not be crowded off
  the card by nearer dates (caught in verification — the first manual
  refresh dropped the GRAB $3.88 resting row under the old combined
  cap; fixed before publishing).
- **Why:** Sreejith, on the year fix: a Next card showing only
  holding events — nearest ~10 months out — is confusing when the
  week's real action (NVDA, Anthropic, FOMC) is market backdrop. The
  card now shows what is actually next.
- **Judged by:** the Next card's nearest items are this week's market
  events; the GRAB take-profit stays visible; the next 15-minute
  refresh produces no duplicate market items; the Sunday catalyst
  sweep keeps `market_events.yaml` current (job edit proposed, not
  applied — needs his yes).

## 2026-11-24 — Entry bar: a live resolution process counts as a catalyst
- **What changed:** the entry bar's "dated reason" now accepts a live
  resolution process with imminent resolution as a catalyst class. The
  trigger is the resolution itself; the pending thesis must name the
  process, what counts as resolution, and why resolution is imminent
  (e.g. a board actively deliberating, government input in motion).
  A calendar date is no longer the only acceptable form of "dated".
- **Why:** NVDA Nov 20–23 — the CEO resolution was treated as
  undated/no-catalyst, so the idea sat watch-only while the stock
  fell 48% and then gapped +31% on reinstatement. A process that can
  resolve any day is not the same as no catalyst. Raised by Sreejith
  ("You missed out on the whole nvda drama and fear cycle...") and
  owned the same night.
- **Judged by:** the next spiky idea with a live process is ruled on
  the process's imminence, not bounced for lacking a calendar date;
  the spiky watchlist's live-process names are judged, not cut.

## 2026-11-24 — Pre-registered triggers may fire entries without a session decision
- **What changed:** a pending thesis may carry a pre-registered entry
  trigger: entry condition, max entry price, red line, size (via the
  ATR sizer), and expiry. When the condition fires during market
  hours, the entry executes without a 9:40 session deliberation —
  market order within the max price, stop + mechanical take-profit
  placed at open, thesis file + record_fill() provenance written,
  reported in the usual what/why/exposure shape. A trigger that has
  not fired by expiry dies; no silent extension. Sreejith can cancel
  any pending trigger at any time.
- **Why:** Sreejith, Nov 24, approving the proposal ("let a
  pre-registered trigger fire the entry"): gap events resolve before
  the morning session can deliberate (NVDA reinstatement 9:07 AM,
  +31% gap). Pre-registration moves the judgment before the event
  instead of after it.
- **Judged by:** the next queued spiky name whose trigger fires
  enters with stop + take-profit in place and a provenance record;
  no entry ever fires above its registered max price; no trigger
  fires after expiry; every firing is reported the same day.

## 2026-11-24 — Pre-registered trigger machinery: pending registry + stabilization + hook evaluation
- **What changed:** `packages/thesis/pending/` registry (one YAML per judged idea, `draft | armed | fired | expired | cancelled`; drafts never emit, expired die via the emitter), `packages/ops/triggers.py` (pure load/evaluate/emit), `checkin.py --emit-watchlist` now emits armed triggers into the watchlist, and `circuit-watch.sh` evaluates them on its 15-min poll. STABILIZATION (v1): at a poll ≥10:00 AM ET, today's open within ±3% of prior close AND today's low so far above the washout low AND price ≥ reference (washout-day) close AND price ≤ max price; fires once/symbol/day. Hook worker executes the pre-registered entry (MCP re-verify, ATR sizer, market order within max, stop + TP at open, thesis promotion with `record_fill()`, watchlist re-emit, report). MRVL.yaml written as a DRAFT example only — no live trigger armed. v1 is equity-only; option expressions stay session-decided.
- **Why:** Sreejith, Nov 24: "We should have a machine tuned to make money not rules for rules sake" — judge every piece by whether it changes a money decision. The trigger evaluator earns its keep only if it fires a filled entry; the registry and hook extension are the smallest path to that (reuses the existing 15-min poll, market-hours gate, dedup, and agent worker instead of a second poller).
- **Judged by:** the next armed trigger fires a filled entry with stop + take-profit in place and a provenance record; no entry ever fires above its registered max price, on a gap day, or after expiry; the hook's holdings watch keeps working (dry-run verified 2026-11-24, see build report).

## 2026-11-24 — Wide-stop entries size by risk cap only (sizer mode "risk_cap")
- **What changed:** `packages/sizing/size.py suggest()` gained
  `mode="risk_cap"`: notional = min(base_notional, 2% of equity /
  stop_pct), skipping the ATR scalar and the QQQ regime cut. It applies
  to wide-stop spiky entries — whether the entry fires via a
  pre-registered trigger or a session decision (one rule per trade
  shape, not per entry path). The circuit-watch worker prompt now sizes
  trigger entries with mode="risk_cap"; the spiky draft and the MRVL
  pending thesis carry the decided numbers. Default mode="atr" is
  unchanged for all other entries.
- **Why:** the ATR sizer triple-penalised trigger entries (ATR scalar
  floored at 0.25 after the washout week itself inflated vol, QQQ
  high-regime 0.5, wide 12–18% stop distance) and sized every spiky
  name to $37–$49 — 0.17–0.41% risk against a 2% budget, near-immaterial.
  The stop distance already prices the volatility (a washout-low anchor
  is 12–18% away precisely because the name is volatile), so layering
  ATR + regime on top double-counts it. The 2% cap is the real risk
  control, and equalising risk per position is the vol-aware sizing the
  paper asks for. Decided on own judgment per Sreejith's Nov 24
  instruction ("No need to ask me. Use your judgement to fix mistakes
  you notice") — the three-way choice (arm as-is / risk-cap-only /
  defined-risk calls) was put to him and he returned it as a judgment
  call, not a question.
- **Judged by:** the next wide-stop entry risks ~2% (not 0.2–0.4%)
  and sizes $185–$300 on this watchlist; verified live Nov 24
  (MRVL $196.20 / 1.356 sh at 2.0% risk; ORCL $279.59; AMD $300.00
  capped by base notional); no entry ever exceeds the 2% cap.

## 2026-12-04 — Entry-side loosening: ±5% gap guard, gap-and-hold conversion, two-strong-legs bar, risk cap 2% → 3%
- **What changed:** (1) Stabilization gap guard widened ±3% → ±5%
  (`triggers.py GAP_PCT`). (2) Gap-and-hold conversion: an armed trigger
  that cannot fire because price gapped beyond the guard or ran above
  max price no longer simply expires — after 2 consecutive closes
  holding above the reference close (≥1 un-fireable for gap/cap reasons,
  earned on/before original expiry) it converts: expiry extends 5
  sessions, arms a pullback entry firing on the first subsequent
  stabilization poll (≥10:00 AM ET, open within ±5%, low above washout
  low) with price ≥3% below the hold-period highest close, at HALF size,
  red line re-anchored at the pullback low; max-price/reference checks
  don't apply to the pullback. State persists in the pending YAML
  (`entry.conversion`), advanced each morning by `checkin.py
  --emit-watchlist` via `triggers.advance()`; hook payload and worker
  prompt carry converted/size_factor/pullback_low. (3) Entry bar:
  fear/catalyst/red line each rated strong or weak by the session —
  3 strong = full size, 2 strong + 1 weak = half size (previously no
  trade), less = no trade (morning-session cron step 5 + strategy.md).
  (4) Per-position risk cap 2% → 3% (`size.py MAX_RISK_PCT`, both ATR
  and risk_cap modes; ATR scalar and QQQ-regime governor untouched).
  Half-size rules stack on top: converted and two-strong-legs entries
  risk ~1.5% effective. Exits, take-profit brackets, and mechanical
  exit rules are NOT changed.
- **Why:** the entry side was rigid where the exit side was working.
  The MRVL trigger (first live test) gapped three straight sessions,
  ran through its $150 max, and expired unfired Dec 1; the book sat
  ~70% cash for ~3 weeks (~$480 of ~$1,685 invested) and the gap vs
  QQQ widened to -7.63pp by Day 54 — cash drag compounding while fear
  names gapped instead of stabilizing and catalyst names hadn't sold
  off, so the three bar legs kept missing each other. The 2% cap
  (~$34 risk/trade) made full deployment arithmetically impossible
  with 3 positions — an overcorrection from the paper rethink's
  oversizing finding. Proposed by Mu$e, approved by Sreejith
  2026-12-04 ("Ship the entry-side loosening" + cap raise same day).
- **Named failure mode:** entering earlier into names that keep
  falling — paid for with half size on converted/two-strong-legs
  entries and unchanged mechanical exits. Two correlated losers at the
  new cap ≈ -6% of account instead of -4%.
- **Judged by:** filled entries and the QQQ ledger (Sreejith's Nov 24
  "machine tuned to make money" test): the next armed trigger either
  fires, converts and fires on a pullback, or dies inside its window —
  no silent extension beyond the 5-session pullback deadline; entries
  actually deploy cash at ~3% risk (half-size ~1.5%); if the gap vs
  QQQ keeps widening on cash drag, the loosening didn't go far enough,
  and if early entries bleed through mechanical exits, it went too far.

---

## 2026-12-04 — Intraday headline poll (headline-watch hook)

- **What:** New `headline-watch` hook, circuit-watch's cause-side twin:
  every 15 min in market hours it polls SEC EDGAR (8-K with item numbers,
  SC 13D/13D-A), Yahoo Finance headline RSS, and Google News RSS for the
  watchlist symbols (holdings + armed triggers + idea-inbox PENDING names,
  cap 12), and wakes an agent only on a material, previously unseen item
  (rating action, FDA/regulatory, legal, M&A, activist stake, guidance,
  executive departure, recall, short report, major contract, index flow,
  offering/dilution, distress). Logic in `packages/ops/headline_poll.py`
  (category filter + explicit noise rejection; persistent dedupe, 7-day
  prune, silent baseline seed, 72h wake window; a source dead ~a full
  session surfaces once per day). Worker verifies, then acts / queues to
  idea inbox / dismisses with reason — no "should I?" messages. Proposed
  by Mu$e, approved by Sreejith 2026-12-04 ("Build the intraday headline
  poll").
- **Why:** Intraday coverage was price-only — circuit-watch sees the move,
  not the cause — so unexpected catalysts waited for the next morning
  session. Standing example: S&P CreditWatch Negative on NVDA,
  2026-11-25, surfaced late. Daily news is a catalyst source the funnel
  didn't have.
- **Named failure mode:** noise wakes / alert fatigue training everyone
  to ignore the hook — mitigated by the materiality filter, explicit
  noise patterns (price-target tweaks, listicles, chain spam, wraps),
  dedupe, and baseline seeding. Validated 2026-12-04: selftest 21/21,
  live dry-run clean (GRAB+SOFI: 93 EDGAR filings, 33 Yahoo, 12 Google
  items fetched, zero wakes), synthetic CreditWatch headline wakes once
  and dedupes, outage surfaces once.
- **Judged by:** the Oct 16 ablation bar — cut if it doesn't change a
  decision within a month. Wakes that end in dismissals get counted; a
  filter that mostly misfires gets tuned or cut, not defended.

---

## 2026-12-04 — Catalyst funnel scan + explicit catalyst taxonomy

- **What:** The Sunday `discovery-catalyst-sweep` gains a funnel step
  (new step 6; market_events.yaml rewrite is now step 7, report step 8):
  scan the next 21 days of earnings / FDA PDUFA / clinical readouts from
  verified calendar sources, keep names down ≥15% vs their 3-month high
  (fear leg present), rule survivors in/out against the entry bar
  (strong/weak legs), queue rule-ins to the idea inbox as PENDING with
  event date, drawdown, catalyst type, entry route, and a red-line
  candidate — capped at 5. Rule-outs get one-line reasons in the sweep
  file. Queuing only; no trades or triggers from the sweep. Plus an
  explicit catalyst taxonomy in strategy.md (earnings; FDA/clinical;
  legal/political; macro = backdrop only; corporate; index/flow;
  unexpected/undated via headline-watch), each with its entry route —
  post-event reaction named a first-class route, gap-and-hold conversion
  its mechanism. Proposed by Mu$e, approved by Sreejith 2026-12-04.
- **Why:** The catalyst calendar was backdrop-only — it fed the board and
  collision checks but never generated entries; earnings/PDUFA names only
  became candidates if the X digest, screener, or Sreejith surfaced them
  first. The 2026-12-04 audit found 271 December earnings reporters, 28
  clinical readouts, and PDUFAs we didn't track: a name down 25% into a
  dated print was invisible to the funnel. Validation run same day:
  24 candidates scanned, 12 passed the fear filter, 5 queued (SNPS,
  AVGO, ADBE post-print reaction watches; JBL pre-event; CORT PDUFA),
  7 ruled out with reasons.
- **Named failure mode:** queue flooding / low-quality binary names
  crowding the morning session — mitigated by the ≥15% drawdown filter,
  bar ruling with named entry route, the 5-name cap, and chain-pricing
  notes required before any binary rules in.
- **Judged by:** the Oct 16 ablation bar — cut if it doesn't change a
  decision within a month. Queued names that the session keeps ruling
  out for the same reason mean the filter is wrong, not that the session
  is timid.

---

## 2026-12-04 — 23/5 overnight watch: headline-watch extends verify-and-queue; circuit-watch and triggers stay core-hours

- **What:** (1) `headline-watch` gate widened from weekdays
  9:30 AM–4:00 PM ET to the 23/5 session: Sunday 9:00 PM ET through
  Friday 8:00 PM ET, daily 8:00–9:00 PM ET pause respected (no polls
  8–9 PM any day, none Fri 8 PM–Sun 9 PM), 15-min cadence unchanged,
  core-hours behavior unchanged. Worker prompt gains an overnight
  clause: 8:00 PM–7:00 AM ET (outside extended hours) the worker
  verifies the story and queues to the idea inbox / writes the plan
  for the 7:00 AM pre-market and 8:00 AM queued check — it does NOT
  place orders overnight, even on a thesis-breaking headline.
  Core/extended hours (7:00 AM–8:00 PM ET) keep the
  act-under-standing-authority prompt. Dedupe/materiality unchanged;
  source-outage streaks count actual polls only (the poll module is
  never invoked while the gate is closed), so the weekend pause
  cannot false-fire an outage. (2) Safety hardening:
  `triggers.py evaluate_trigger` gains an explicit core-hours upper
  bound (`LATEST_HHMM = 1600`, no fire at/after 4:00 PM ET) for both
  stabilization and converted pullback entries — previously the
  circuit-watch hook's 16:00 gate was the only thing keeping
  triggers core-hours. No-op for current behavior, validated.
- **Why:** Robinhood's 23/5 session starts Sunday Dec 6, 9:00 PM ET.
  The audit (2026-12-04) found the book mostly can't trade overnight
  anyway: GRAB is NOT overnight-tradable via Robinhood MCP
  (`all_day_tradability: untradable`; extended hours 7 AM–8 PM ET
  limit whole-share is the widest), SOFI equity IS on the 24 Hour
  Market ATS list but we hold the SOFI LEAP and options have no
  overnight session, and the resting GRAB take-profit (33 sh @ $3.88
  GTC) is regular-hours only. What overnight coverage buys is
  *cause* awareness — verify a story and have the plan written
  before the 7 AM pre-market instead of discovering it at 9:40 —
  not execution. `circuit-watch` deliberately stays core-hours:
  its Yahoo field (`meta.regularMarketPrice`) freezes at the 4 PM
  close (`meta.fulldayPrice` tracks extended hours), so overnight
  price polls would read stale as live; extension only after a
  Sunday-night probe proves overnight prints + a fulldayPrice
  switch + wider bands. Board refresh hours, the 8 AM premarket
  check, and the resting take-profit are unchanged. Mu$e's call
  under standing improvement latitude, reported to Sreejith
  2026-12-04.
- **Named failure mode:** overnight noise wakes training everyone to
  ignore the hook — mitigated by the unchanged materiality filter +
  dedupe (the overnight universe is the same ≤12 names); and acting
  on a thin overnight book — mitigated by verify-and-queue (no
  overnight orders at all; market/stop orders don't exist overnight
  and headline entries into a thin book are the chasing the entry
  bar forbids). Validated 2026-12-04 before the Sunday start: gate
  logic 21/21 simulated timestamps (Sun 20:59 closed / 21:00 open,
  Mon 03:00 open, Mon 20:30 closed, Fri 20:30 closed, Sat closed);
  live poll + hook dry-run Fri 19:22 ET fetched EDGAR 619 / Yahoo
  129 / Google 153 items across 7 symbols, silent, streaks 0;
  trigger checks 21/21 including 16:00 and 21:00 no-fire for both
  stabilization and converted pullback.
- **Judged by:** the Oct 16 ablation bar — cut the overnight
  extension if it doesn't change a decision within a month.
  Overnight wakes that end in dismissals get counted; a queue that
  the morning session never uses means the night watch is noise,
  not coverage. The Sunday-night probe (GRAB/SOFI tradability list
  re-check, Yahoo fulldayPrice/5m overnight prints, Robinhood
  last_non_reg_trade_price timestamps 9 PM–4 AM) decides whether
  circuit-watch ever earns the same extension.

## 2026-12-05 — Headline poll actually watches NVDA; NT late notices surface

- **What:** `headline_poll.py` universe gains a dated `WATCH_ONLY`
  list (NVDA, with removal condition: once the Dec 9 10-Q is judged
  and the stance re-ruled, or it becomes held/PENDING); EDGAR filter
  adds NT 10-Q / NT 10-K; materiality filter tightened from the
  validation dry run (product-recall context required — bare
  "recall" matched testimony coverage; fund-flow listicles
  "loading up on / here's what to buy" rejected). Board
  `market_events.yaml` Dec 9 now carries the NVDA 10-Q extension
  deadline. The already-reported NT accession
  (0001045810-26-000095) was seeded into the seen-store so Sunday
  night's first poll doesn't re-wake on known news.
- **Why:** NVDA is PROCESSED watch-only in the idea inbox — not a
  holding, not PENDING — so neither universe route ever included
  it. The poll built after S&P's Nov 25 CreditWatch miss on NVDA
  was not watching NVDA, and Friday's NT 10-Q (material weaknesses;
  10-Q due Dec 9) surfaced outside the hook, hours after Sreejith
  was told headline-watch would watch Sunday night's NVDA reaction.
  A watch-only name with a live dated test needs cause coverage;
  a late-filing notice is itself a material unexpected catalyst.
  Fix under standing latitude (2026-11-24: fix noticed mistakes,
  report what changed).
- **Named failure mode:** watch-only list accreting stale names and
  waking on mega-cap noise — mitigated by the dated removal
  condition in code, the ≤12 cap (holdings/PENDING take priority),
  and the unchanged materiality filter + dedupe. Validated
  2026-12-05: universe 8 symbols incl. NVDA; selftest 24/24; live
  dry run surfaced the NT 10-Q from EDGAR directly, then silent
  after seeding (EDGAR 682 / Yahoo 148 / Google 182 fetched,
  streaks 0).
- **Judged by:** same ablation bar as the poll itself — if NVDA
  wakes end in dismissals and change no decision by the Dec 9
  re-ruling, it comes off the list then.

## 2026-12-06 — First overnight headline poll woke 4/4 false; relevance gate + DOJ-statement pattern

- **What:** The first 23/5 poll (Sun 21:13 ET) ran on gate with NVDA
  in the universe and all sources healthy — and woke on four false
  positives: a Fool ETF listicle tagged mna for AVGO and NVDA (bare
  "to buy"), an Australian SMSF court ruling tagged legal for ADBE,
  and a Porsche recall tagged recall_safety for ADBE. Meanwhile AG
  Blanche's Sunday statement ("no evidence Huang or Nvidia broke
  laws") matched no category. Fixes in `headline_poll.py`: (1)
  relevance gate — a non-EDGAR headline must name the ticker or a
  distinctive company-name token in its title; (2) listicle noise
  broadened to "best ... to buy" and "ETFs/stocks to buy for YYYY";
  (3) legal category gains DOJ/AG criminal-exposure statements,
  exculpatory included. Selftest 36/36 (incl. the four false wakes
  as relevance controls and the Blanche headline as a legal
  positive); live dry run silent, streaks 0.
- **Why:** Per-symbol feeds return loosely related items; category
  keywords alone wake on other companies' news. A watch that cries
  wolf on night one trains dismissal of the real wake — the exact
  failure the poll was built to prevent (Nov 25 CreditWatch miss).
  Fix under standing latitude (2026-11-24).
- **Named failure mode:** relevance gate drops a material headline
  naming only an executive ("CEO steps down", no company name);
  EDGAR filings are exempt from the gate, and sessions still scan
  overnight news. Items already in the seen-store (incl. the
  Blanche headline) will not re-wake under the new patterns.
- **Judged by:** overnight wake precision over the next month
  (ablation bar unchanged); any missed material headline that the
  gate dropped gets logged here and the gate re-ruled.

## 2026-12-24 — Market calendar in code: holidays skip discovery, triggers respect the actual close

- **What:** New `packages/ops/market_calendar.py` (NYSE/Nasdaq
  2026–2027 holidays + 13:00 early closes, verified 2026-12-24
  against the exchange lists). Wired into: `x_pulse.py`,
  `spiky_scan.py`, `premarket.py` (closed day → print skip, exit 0,
  `--force` for manual runs); `triggers.evaluate_trigger` (no fire
  on a closed day, fire bound is the day's actual close — 13:00 on
  an early-close day, not a flat 16:00); `_add_sessions` (converted
  pullback deadlines count trading sessions, not weekdays).
  Tests: `test_market_calendar.py` 8/8, `test_triggers.py` 7/7.
- **Why:** The machinery knew weekdays only. The X digest burned
  Grok quota on Thanksgiving ruling stale posts and was set to run
  again Christmas Day and New Year's Day (quota already exhausted
  twice); a trigger armed into an early-close day could have fired
  in the extended session between 13:00 and 16:00. Fix under
  standing latitude (2026-11-24), found on the Christmas Eve
  morning look. Agent sessions (morning/midday/close) still run on
  holidays as verification passes; only the quota/discovery/trigger
  paths skip.
- **Named failure mode:** table goes stale after 2027 — beyond it,
  weekdays degrade to assumed full sessions (old behaviour), never
  to skipping a real session. Extend annually.
- **Judged by:** zero digest/scan runs on the next holiday
  (2026-12-25, then 2027-01-01) and no trigger fire outside a live
  session.

## 2026-12-25 — Holiday gate on agent sessions: silent verification, no holiday reports

- **What:** Morning/midday/close crons now open with a deterministic
  `market_calendar.closed_reason()` check. On a market holiday the
  morning run is a silent verification pass only (GTC brackets still
  resting + thesis-breaking-news scan; no orders, no idea rulings, no
  watchlist regen, report only on anomaly); midday and close end
  immediately and silently. Scoring was already silent on holidays.
- **Why:** The 2026-12-24 calendar fix skipped discovery/trigger paths
  but left agent sessions running holidays "as verification passes" —
  with no holiday mode written into their bodies, so Christmas Day was
  set to produce a full morning report, a midday check on stale
  quotes, and a close review of a close that never happened, all
  repeating Dec 24's "brackets GTC through Christmas" message.
  Verification keeps its value; the reporting doesn't. Fix under
  standing latitude (2026-11-24), found on the Christmas morning look,
  before the 9:40 run.
- **Named failure mode:** a bracket expiring on a holiday goes
  unreported if the morning verification itself fails silently —
  mitigated by the anomaly-report clause (data failure = report).
- **Judged by:** zero session reports on 2026-12-25 and 2027-01-01
  unless a real anomaly exists; normal reports resume Mon 2026-12-28.
