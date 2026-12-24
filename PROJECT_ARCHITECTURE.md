# InstaClean — Project Architecture

## 1. Goals and non-goals

**Goals:** local-first Windows desktop app that imports Instagram's official data export,
computes relationship facts (who doesn't follow back), classifies activity from *observed
evidence only*, assesses spam/bot-likeness with explainable indicators, protects a permanent
whitelist, and runs a human-in-the-loop review workflow with a full audit trail.

**Non-goals (deliberate, permanent):** automated unfollowing, bulk actions on Instagram,
scraping, private/unofficial APIs, cookie/session extraction, CAPTCHA solving, rate-limit
evasion, any cloud component, telemetry.

## 2. Layering

```
┌─────────────────────────────────────────────────────────────────────┐
│ app/ui            PySide6 pages, widgets, dialogs (no business rules) │
├─────────────────────────────────────────────────────────────────────┤
│ app/context.py    composition root (wires paths, settings, services) │
├──────────────────────────────┬──────────────────────────────────────┤
│ app/services  (stateful)     │ app/services  (pure, deterministic)  │
│  import_service              │  activity.classify_activity          │
│  analysis_service ──────────►│  suspicion.assess_suspicion          │
│  review_service              │  decision_engine.decide              │
│  whitelist_service           │                                      │
│  observation_service         │ app/importers (pure parsing)         │
│  query_service / export      │  sources (zip/dir/files, safe)       │
│  demo                        │  instagram_export (JSON + HTML)      │
├──────────────────────────────┴──────────────────────────────────────┤
│ app/database      SQLAlchemy models, Database (sessions, migrations), │
│                   maintenance (backup / restore / delete-all)         │
├─────────────────────────────────────────────────────────────────────┤
│ app/browser       Playwright controller (worker thread), URL policy,  │
│                   ReviewNavigator                                    │
├─────────────────────────────────────────────────────────────────────┤
│ app/core          enums, errors, config/settings, normalization,     │
│                   pydantic input schemas                             │
└─────────────────────────────────────────────────────────────────────┘
```

Rules: UI → services only. Services own transactions (`Database.session()`), return plain
dataclasses (never live ORM objects). Engines are pure functions with no I/O, which makes the
critical logic exhaustively unit-testable.

## 3. Data flow

```
Export ZIP/folder/files ─► sources (safe read) ─► instagram_export.parse ─► ParsedExport
   ─► ImportService (snapshot upsert, one transaction) ─► AnalysisService.recompute_in
User observation (manual / browser review) ─► ObservationService ─► recompute_in(account)
AnalysisService:  observations ─► classify_activity ┐
                  profile snapshot ─► assess_suspicion ├─► decide() ─► account_assessments
                  protected_accounts ───────────────┘
ReviewService: queue = actionable ∧ following ∧ state∈{pending,skipped} ∧ NOT protected (SQL)
   approve ─► APPROVED (to-do) ─► user unfollows on Instagram ─► confirm ─► COMPLETED
                                                              └► cleanup_history row
```

## 4. Database schema (v3)

| Table | Purpose | Key constraints / indexes |
|---|---|---|
| `schema_meta` | schema version | PK `key` |
| `import_sessions` | every import attempt (success/failure), counts, warnings | — |
| `accounts` | one row per username: relationship snapshot, review state, latest profile snapshot | `username` UNIQUE; idx `is_following`, `is_follower`, `review_state` |
| `activity_observations` | evidence: content type, seen/none-visible, content date, observed_at, confidence, source | FK→accounts CASCADE; idx (`account_id`,`content_type`) |
| `account_assessments` | latest engine output per account (activity, suspicion, category, reasons, priority) | PK/FK `account_id` CASCADE; idx `category`, `actionable`, statuses |
| `protected_accounts` | whitelist (username, reason, note) — not FK, may precede import | `username` UNIQUE |
| `review_records` | append-only audit log of every review action | FK SET NULL; idx (`account_id`,`created_at`) |
| `cleanup_history` | confirmed manual unfollows with snapshot of reasons | FK SET NULL; idx `username`, `completed_at` |
| `relationship_snapshots` (v3) | full followers / following list of each successful import, for the Changes page | FK→import_sessions CASCADE; UNIQUE (`import_id`,`kind`) |
| `pending_requests` (v2) | follow requests you sent, not yet accepted: date, your "cancelled" mark, whether the latest export still lists it | `username` UNIQUE; idx `requested_at` |

* All datetimes are timezone-aware UTC via the `UTCDateTime` type (naive datetimes rejected).
* SQLite pragmas: `foreign_keys=ON`, `journal_mode=WAL`, `synchronous=NORMAL`.
* **Migrations:** `MIGRATIONS[version]` append-only; `Database.initialize()` applies missing
  steps, each in its own transaction; refuses databases newer than the app.
* **Backup/restore:** SQLite online backup API; restore validates header, integrity check and
  schema version, and takes a safety backup first.

## 5. Key rules

### Whitelist (defence in depth)
1. `decide()` returns `PROTECTED`, non-actionable, *before* evaluating any other rule.
2. Queue SQL excludes usernames in `protected_accounts` regardless of stored assessment.
3. `ReviewService.apply` refuses APPROVE/COMPLETE for protected accounts inside the transaction.
4. Protecting an APPROVED/SKIPPED account resets it to PENDING and logs a review record.

### Activity classification
* Recency = newest dated content of **any** type (post, reel, story, other) within threshold
  (default 30 days) → `recently_active`.
* `potentially_inactive` requires: dated content exists, all of it older than threshold, AND
  posts + reels were checked within the freshness window (default 14 days). Story checks raise
  confidence (low → medium) but their absence is never evidence. Confidence is never `high`.
* No observations → `unknown`; observations without dated content → `insufficient_evidence`.
* `last_activity_at` is only ever the date of observed content.

### Suspicion assessment
Strong indicators (reviewer flags, spam-bio patterns, shortener/IP/abused-TLD links) score
points; weak signals (no photo, few followers, high following ratio, no posts, digit-heavy
username) add at most +2 **and only when a strong indicator exists**. Unreviewed profile with
no strong indicators → `insufficient_evidence`. Thresholds: ≥3 potentially, ≥6 high.

### Decision engine
`protected` → `not_followed` → `both` (non-follower ∧ inactive) → `non_follower` →
`potentially_inactive` → `potentially_suspicious` → `recently_active` → `insufficient_evidence`.
Actionable = first four action categories. Every recommendation carries reasons.

## 6. Browser automation boundaries
`BrowserController` runs Playwright's sync API on a dedicated thread and exposes only:
`launch`, `open_profile(username)`, `open_profile_checked(username)` (also returns the HTTP
status and final URL, used to detect missing profiles and login/checkpoint redirects),
`open_url(url)` (policy-gated), `current_url`, `is_open`, `close`. Visible window by default, installed Edge/Chrome first (no browser download), optional
persistent profile under the data dir so the *user* can log in once. The app never reads
cookies, storage or page content, and never clicks or types. Demo mode resolves profiles to
local synthetic HTML pages.

### Run mode
`services/cleanup_run.CleanupRun` is a pure state machine: approved ids, position, outcomes
(confirmed, skipped, protected, failed), timing and the daily soft-limit check. `ui/run_mode.RunModeWindow`
is an always-on-top panel that drives it. It opens each profile through `open_profile_checked`
and records outcomes **only** through `ReviewService.apply`, so the whitelist and transition
rules still apply (`COMPLETE` needs `confirm_manual_unfollow=True`, which is the user's keypress).
Safety behavior:
* before every profile, the account is re-read, and one that is no longer `APPROVED` or is now
  protected is skipped;
* navigation results are tagged with a token, so a late response can't act on the wrong
  account;
* HTTP ≥ 400 auto-skips, three failures in a row pause the run, and a login or checkpoint page
  pauses it;
* the confirm button is disabled until the profile has loaded;
* buttons never take keyboard focus, so `Space` can only mean "confirm".

## 7. Threading
* UI thread: Qt only.
* Background imports: `ThreadPoolExecutor` → results marshalled back via a `QObject` relay
  signal (queued connection).
* Browser: single dedicated worker thread; futures marshalled the same way.
* SQLite: one connection per session, `check_same_thread=False`, WAL for concurrent reads.

## 8. Security & privacy
Local-only data dir (`./data` from source, `%LOCALAPPDATA%\InstaClean` when frozen,
`INSTACLEAN_DATA_DIR` override). ZIPs are read in memory with path-traversal, size, entry-count
and compression-ratio guards. Import history stores file names, not paths. Logs record counts
and error types; a redaction filter masks handles/profile URLs. CSV exports neutralise formula
injection. Delete-all wipes records and the browser profile.

## 9. Directory layout
```
app/        core/ importers/ database/ services/ browser/ ui/ utils/  context.py
assets/     fonts/ (Inter, OFL), icons/ (Lucide, ISC), app.ico; resolved via theme.asset_dir()
tools/      screenshots.py (visual QA renders from demo data)
tests/      unit + integration + pytest-qt + optional real-browser tests
assets/     icons (future)        docs/  screenshots & extra docs
data/       runtime data (git-ignored)   exports/  user CSV exports (git-ignored)
```
