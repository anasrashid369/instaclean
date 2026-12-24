# Changelog

All notable changes are documented here. Format: [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

## [1.1.0] - 2026-12-24
A design and usability release. The analysis and the database are unchanged: schema v3, no
migration.

### Added
- **Design system**: centralised tokens (colour, type, spacing, geometry) in `app/ui/theme.py`
  with a stylesheet generated from them. Dark-first palette, bundled **Inter** font (OFL) and
  **Lucide** icons (ISC), hollow vs filled status markers so uncertain states never look
  like results. Documented in `DESIGN_SYSTEM.md`, `UI_UX_GUIDELINES.md` and `VISUAL_QA.md`.
- New app icon and brand mark (`app/ui/branding.py`, `assets/app.ico`), plus a Windows version
  resource on the exe.
- Grouped sidebar navigation (Overview, Accounts, Cleanup, App) with icons and Ctrl+1–9.
- **Account detail panel** on every account list, the Review Center and Browser Review. It
  separates "newest content seen", "none visible (a check, not proof)" and "not checked", and
  shows confidence, reasons and review history.
- Dashboard: real metric strips, a **Recent activity** feed built from imports, review
  decisions, protections and cancelled requests, and an evidence overview.
- **Undo** from toast notifications for approve, keep, skip, protect, remove protection and
  "mark request cancelled".
- Context menus on account tables: Open in Browser Review, Record observation, Protect, Remove
  protection, Copy username(s).
- Protected Accounts: edit reason and note, Delete key, Undo after removal, header actions for
  paste and import.
- Browser Review: a browser state indicator (idle, launching, opening, running, error with a
  fix).
- Esc in search fields clears the search, and a second Esc returns to the table.
- Specific empty states (icon, title, next step) on every list.
- `tools/screenshots.py`: renders every screen from demo data at 4 sizes, plus empty-install
  and dialog renders, for visual QA and the README.
- 7 UI tests (undo paths, context-menu protect, recent activity, theme assets, Esc), bringing
  the total to 174.

### Changed
- All pages were redesigned on the shared components: page header, toolbar, `TablePanel`
  (32-px rows, dividers, toned status columns, header tooltips, comma-formatted counts),
  action bars.
- Review Center: tabs with counts, an approved list labelled "to unfollow", and action
  buttons disabled without a selection.
- Import page: numbered steps, a progress state, resolution hints on failure.
- The observation form fits 1280-px windows. The observation dialog scrolls on short screens.
- Muted text colour lightened for WCAG AA contrast (4.7:1).

### Fixed
- Browser Review crashed its detail panel when the selected list was empty.
- Non-Followers columns overflowed at 1920 px. The duplicate "Protected" column was removed
  from the screen (CSV export keeps it).
- The Run mode window rendered with a white background.
- Checkbox indicators clipped inside the observation form.

### Removed
- `app/ui/style.py`, replaced by `app/ui/theme.py`.

## [1.0.0] - 2026-12-24
First public release.

### Added
- **Changes** page: who started following you, who stopped, whom you followed and unfollowed,
  between your two most recent imports. Every import now stores its lists (schema v3); on
  upgrade the current lists become the baseline, so the next import is compared right away.
  Notes say plainly that a "lost" follower may also be a deactivated account.
- **Unverifiable** filter on Non-Followers: accounts you checked that are private with nothing
  dated visible and no strong spam signals. It is labelled as "can't verify", never as bot or
  inactive. A new "Profile seen" column lists what you saw (private, posts, weak signs).
- Dashboard shows pending requests and the changes since your previous import.
- Demo mode includes an earlier import (for Changes) and private, empty non-followers.
- **Pending Requests** page: follow requests you sent that were not accepted yet, read from
  `pending_follow_requests` (2025+ `label_values` format, older format and HTML), listed newest
  first with how long each has been waiting. Open profile (Ctrl+O), "Cancelled on Instagram ✓
  & next" (Ctrl+Enter), undo, filters and CSV export. You cancel on Instagram; InstaClean only
  records it. Re-imports drop requests that are no longer pending and keep your marks.
- Database schema v2 (`pending_requests` table) and v3 (`relationship_snapshots`), with
  automatic in-place upgrades.
- Import summary explains why Following can be higher than the count on your profile
  (Instagram's file still lists accounts deactivated or deleted later).
- **Run mode**: an always-on-top panel for assisted *manual* cleanup of the approved list, with
  Space/S/P/F/R/Esc shortcuts, live progress, seconds per account, a configurable daily
  soft-limit warning (Settings), auto-skip on HTTP errors and a pause on login or checkpoint
  pages. InstaClean still never clicks on Instagram.
- `BrowserController.open_profile_checked` returns the HTTP status and final URL.
- `ReviewService.completed_count_since`.
- Observation templates ("Story up now", "Post + Reel seen, no Story", "Nothing visible",
  "Private account"), with Alt+1–4 shortcuts. Templates never fill in an age you did not enter.
- Browser Review shortcuts: Alt+←/→, Ctrl+O, Ctrl+S, Ctrl+Enter.
- Importer: legacy `connections.json` (2018–2020) exports, millisecond timestamps, follow dates
  in HTML exports (English format; locale-independent parsing; unparsed dates reported).

### Changed
- Removed the empty Name column from Following and Non-Followers. Exports almost never
  include names, and the column pushed other columns off-screen.

### Fixed
- Observation form: an untouched age field silently recorded "0 days ago", which could mark an
  account as recently active. Age now starts blank ("age?"), and saving refuses until it is
  entered.
- Importer: a JSON file keyed `relationships_following_hashtags` (or any key merely *containing*
  `relationships_following`) could be read as the following list. Keys now match exactly.
- Browser Review toolbar was too crowded, and its status text was cut off.

## [0.1.0] - 2026-12-21 (foundation; not released separately)
### Added
- Project foundation: configuration, settings, data directory handling, logging with redaction.
- SQLite schema v1 (accounts, activity_observations, account_assessments, protected_accounts,
  review_records, cleanup_history, import_sessions) with migrations, UTC datetimes,
  backup/restore and delete-all.
- Instagram export importer: ZIP/folder/files, JSON and HTML, old and 2024+ layouts, safe ZIP
  reading, normalization, deduplication, import history, re-import snapshots.
- Non-follower detection.
- Evidence-based activity classifier (posts, Reels and Stories evaluated independently).
- Explainable suspicious-account assessment with capped weak signals.
- Deterministic decision engine with whitelist override.
- Protected-account whitelist with bulk import and export.
- Review workflow (approve, reject, skip, protect, reset, confirm manual unfollow), review log
  and cleanup history.
- Playwright browser controller (visible, worker-thread, navigation only) and review navigator.
- PySide6 desktop UI with 11 pages.
- Demo mode with a synthetic dataset imported through the real pipeline.
- Test suite (unit, integration, pytest-qt, optional real-browser).
