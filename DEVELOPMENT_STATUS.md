# InstaClean — Development Status

**Target MVP date:** Friday, 25 December 2026
**Last updated:** Thursday, 24 December 2026: **v1.1.0 (design system and UI/UX pass)**; v1.0.0 released

## Environment (inspected 2026-12-21)
| Item | Finding | Decision |
|---|---|---|
| OS | Windows 11 Pro | target platform |
| Python | CPython **3.11.9** only (msys2 has a MinGW 3.12 that cannot install PySide6 wheels) | project venv on 3.11; code is 3.11/3.12 compatible (`requires-python >=3.11`). Spec asked for 3.12+: see *Open items*. |
| Git | 2.53, folder **not** a repository | not initialised — commands provided to the owner |
| Existing files | empty folder | no conflicts |
| Browser | Microsoft Edge installed | Playwright uses `channel="msedge"`; no browser download needed |

## Milestone board

Legend: ✅ done & tested · 🟡 done, needs more testing/polish · ⏳ planned · ❌ blocked/descoped

### P0 — Essential
| Feature | Status | Notes |
|---|---|---|
| Project structure, config, settings | ✅ | `app/core` |
| Database schema v3, migrations, transactions | ✅ | `app/database`; v1→current and v2→v3 (with baseline backfill) tested |
| Backup / restore / delete-all | ✅ | SQLite backup API, validated restore |
| Instagram import: JSON / ZIP / folder / HTML | ✅ | safe ZIP reading; 2024+, older and legacy `connections.json`; HTML dates |
| Username normalization, dedupe, validation | ✅ | |
| Import statistics & history, re-import snapshot | ✅ | |
| Non-follower detection | ✅ | |
| Whitelist (add/remove/bulk/export/search/notes) | ✅ | enforced in 3 layers |
| Activity observation model + classification | ✅ | posts/reels/stories independent |
| Suspicion assessment | ✅ | weak signals capped |
| Decision engine | ✅ | deterministic + reasons |
| Review workflow (approve/reject/skip/protect/complete/reset) | ✅ | approval ≠ unfollow |
| Cleanup history + review log | ✅ | |
| Changes between imports (followers/following gained and lost) | ✅ | |
| Unverifiable filter (private + nothing visible, no strong signals) | ✅ | never labelled bot/inactive |
| Pending follow requests (newest first, mark cancelled) | ✅ | verified on the owner's real export (counts only) |

### P1 — Important
| Feature | Status | Notes |
|---|---|---|
| Desktop UI — all 13 pages | ✅ | v1.1.0 design system: tokens, components, undo, shortcuts, empty states; visual QA at 4 sizes (VISUAL_QA.md) |
| Browser-assisted review | 🟡 | navigation + manual observation entry; real-browser tests use local pages |
| Run mode (assisted manual cleanup) | 🟡 | done and tested with a stub browser + real-browser status checks; needs a live instagram.com session (Wed) |
| CSV exports | ✅ | formula-injection safe |

### P2 — Portfolio
| Feature | Status | Notes |
|---|---|---|
| Demo mode (synthetic, separate DB) | ✅ | runs real importer on a synthetic ZIP |
| PyInstaller build | ✅ | rebuilt 2026-12-24: `dist/InstaClean/` (245 MB), zipped `InstaClean-1.0.0-win64.zip` (97 MB); exe started in demo mode with a fresh data folder: schema v3, both demo imports, all tables populated, no errors in the log |
| README, TESTING, CHANGELOG, PORTFOLIO_CHECKLIST, docs/GITHUB.md, release notes | ✅ | `docs/RELEASE_NOTES_v1.0.0.md` |
| Screenshots (demo data only) | ✅ | 8 in `docs/screenshots/`, rendered by `tools/screenshots.py` from demo data; status bar shows no local path |
| Design docs | ✅ | DESIGN_SYSTEM.md, UI_UX_GUIDELINES.md, VISUAL_QA.md |

## Test status
2026-12-24 (v1.1.0): **174 passed, 0 failed, 0 skipped** (incl. 5 real-browser tests). `ruff` clean.
2026-12-23: **168 passed, 0 failed, 0 skipped**. `ruff` clean.
2026-12-22: 142 passed, 0 failed, 0 skipped (`pytest`), including 5 real-browser tests
(headless Edge, local pages). `ruff check .` clean. See TESTING.md.
2026-12-21: 119 passed.

## Not yet verified (honest gaps)
* Browser Review and Run mode against **live instagram.com** (only local pages tested so far):
  owner's checklist in TESTING.md, still open at release. In particular: whether a deleted profile returns HTTP 404 or a 200 "page not
  available" page. If it's 200, the user presses F, and the app does not read page content to
  detect it.
* Real export: ✅ imported by the owner (2026-12-22 export). Following 1916 / followers 1615
  match the files exactly; 5,494 pending requests parsed, all dated. The profile shows 1513
  following. The ~400 difference is accounts the export still lists but that are likely
  deactivated or deleted. That can't be confirmed from the file.
* Packaged exe on a machine without Python.

## Day plan vs. actual
| Day | Planned | Actual |
|---|---|---|
| Mon 21 | env, architecture, DB, data models | ✅ all of that **plus** importer, engines, services, 11-page UI, browser controller, demo mode, exe build (ahead of plan) |
| Tue 22 | import, comparison, whitelist, unit tests | ✅ Run mode (moved up from Wed), importer variants (legacy `connections.json`, ms timestamps, HTML dates), exact-key bug fix, +23 tests. ⏳ owner still to try a real export locally |
| Wed 23 | activity, suspicion, decision, browser foundation | ✅ observation templates + shortcuts, "age?" correctness fix, real-export check, Pending Requests page, Changes page, Unverifiable filter, schema v2/v3, dashboard summary, usability pass over all pages, +26 tests. ⏳ live instagram.com session needs the owner (their login): checklist in TESTING.md |
| Thu 24 | UI, review center, history, integration tests | ✅ (Fri's work pulled forward) v1.0.0: README screenshots, dashboard alignment fix, exe rebuilt and launch-checked, release ZIP, release notes, final test run (168 passed) |
| Fri 25 | final testing, demo, packaging, docs | v1.1.0 design pass done early (Thu 24): design system, all pages redesigned, visual QA at 4 sizes, exe rebuilt with assets, docs. Remaining: owner's live instagram.com check, v1.1.0 tag and release (owner runs the commands) |

## Bugs found & fixed (Wed 23)
- Usability pass (screenshots of every page): an empty Name column pushed columns off-screen
  → removed; the Dashboard didn't mention pending requests or changes → summary line + buttons.
0. "Cancelled ✓ & next" button lost its "&" (Qt mnemonic) → escaped (screenshot review).
1. An untouched age field recorded "0 days ago", which could turn an account "recently active"
   without evidence → blank "age?" and a refusal to save (tests added).
2. The quick-fill row overflowed the form panel → 2×2 grid (found in screenshot review).

## Bugs found & fixed (Tue 22)
1. Importer matched JSON keys by substring, so `relationships_following_hashtags` could be
   imported as accounts you follow → exact key match (regression test added).
2. Browser Review toolbar overflowed, cutting off the status text → status moved to its own line.
3. Run mode reason line joined sentences as ".;" → space-joined (found in screenshot review).

## Bugs found & fixed (Mon 21)
1. HTML import accepted `help.instagram.com` links as usernames → restricted to profile hosts
   (regression test added).
2. Review queue lost priority order because Qt auto-sorted by username → tables start unsorted
   (regression test added).
3. Observation form rendered with black background in Browser Review → stylesheet fix.
4. Encoding corruption introduced by a PowerShell rewrite in `review_service.py` → repaired;
   `.gitattributes` added.

## Known issues / risks
* Instagram's export format changes without notice — parser is tolerant, but new variants
  may need fixtures. HTML exports: dates are not parsed (usernames only).
* Instagram may require login to view profiles and may rate-limit heavy manual browsing; the app
  deliberately does nothing to work around this.
* Python 3.12 not installed on this machine (see below).

## Open items for the owner
1. Optional: install CPython 3.12 (`winget install Python.Python.3.12`) and recreate the venv
   to match the spec's 3.12+ requirement. Code is already compatible.
2. Run Git commands from the delivery report (I do not commit or push).
3. ~~Approve the MIT license~~: approved by the owner on 2026-12-24.
