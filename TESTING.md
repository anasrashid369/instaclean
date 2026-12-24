# Testing

## Running

```powershell
.\.venv\Scripts\Activate.ps1
pytest                     # everything (UI tests run headless via QT_QPA_PLATFORM=offscreen)
pytest -m "not browser"    # skip tests that launch a real browser
pytest tests/test_whitelist.py -v
ruff check .
```

Real-browser tests launch **headless** Edge/Chromium against a local HTTP server. They never
contact Instagram. If no browser can be launched, they are skipped (not failed).

## Latest result

| Date | Python | Result | Lint |
|---|---|---|---|
| 2026-12-24 (v1.1.0) | 3.11.9 (Windows 11) | **174 passed**, 0 failed, 0 skipped (incl. 5 real-browser tests on Edge); v1.1.0 build launch-checked; visual QA at 4 sizes (VISUAL_QA.md) | ruff: all checks passed |
| 2026-12-24 (v1.0.0) | 3.11.9 (Windows 11) | 168 passed, 0 failed, 0 skipped (incl. 5 real-browser tests on Edge); release build launch-checked | ruff: all checks passed |
| 2026-12-23 | 3.11.9 (Windows 11) | 168 passed, 0 failed, 0 skipped (incl. 5 real-browser tests on Edge) | ruff: all checks passed |
| 2026-12-22 | 3.11.9 (Windows 11) | 142 passed, 0 failed, 0 skipped (incl. 5 real-browser tests on Edge) | ruff: all checks passed |
| 2026-12-21 | 3.11.9 (Windows 11) | 119 passed, 0 failed, 0 skipped (incl. 4 real-browser tests on Edge) | ruff: all checks passed |

## Coverage map (spec section 16 → tests)

| Requirement | Test(s) |
|---|---|
| Import JSON | `test_importer.py::test_zip_import_new_and_old_formats`, `test_old_following_format_with_value`, `test_json_files_selected_individually_detected_by_content` |
| Import ZIP | `test_zip_import_new_and_old_formats`, `test_unsafe_zip_member_paths_are_skipped`, `test_zip_bomb_ratio_is_skipped`, `test_not_a_zip_raises` |
| Import HTML | `test_html_export`, `test_json_preferred_over_html_when_both_present`, `test_html_export_dates_are_parsed_when_recognised`, `test_html_date_formats`, `test_html_date_rejects_invalid` |
| Export format variants | `test_legacy_connections_json`, `test_millisecond_timestamps`, `test_similarly_named_lists_are_not_mistaken_for_following` |
| Changes between imports | `test_changes.py`: two-import diff, per-list comparison when an import lacks a list, failed imports ignored, v2→v3 baseline backfill, delete-all, demo page |
| Unverifiable filter | `test_changes.py::test_unverifiable_requires_checked_private_nonfollower_without_strong_signals`, `test_recent_content_is_not_unverifiable`, `test_unverifiable_filter_on_non_followers_page` |
| Pending follow requests | `test_pending.py`: new/old/HTML formats, `recent_follow_requests` ignored, newest-first order, re-import sync, undo, delete-all, v1→v2 upgrade, page flow |
| Malformed files | `test_malformed_json_is_reported_not_crashing`, `test_no_relationship_data_raises`, `test_relationships.py::test_failed_import_is_recorded` |
| Duplicate usernames | `test_duplicates_are_removed_with_normalization`, `test_directory_import_and_multiple_follower_pages` |
| Missing records | `test_records_without_usernames_are_counted`, `test_relationships.py::test_partial_reimport_keeps_missing_list` |
| Non-followers A,B,C,D vs A,C → B,D | `test_relationships.py::test_non_followers_following_minus_followers` |
| Post 365d + Story 2d → recently active | `test_activity.py::test_old_post_but_recent_story_is_recently_active` |
| Reel 5d → recently active | `test_activity.py::test_recent_reel_is_recently_active` |
| No observable content → insufficient evidence (unless historical evidence) | `test_no_observable_content_is_insufficient_evidence`, `test_no_visible_content_now_but_historical_evidence_is_inactive`, `test_no_observations_is_unknown` |
| Missing story ≠ inactivity | `test_missing_story_data_is_not_evidence_of_inactivity`, `test_stale_checks_are_not_adequate_evidence` |
| Whitelisted account meeting all conditions excluded | `test_whitelist.py::test_protected_account_meeting_all_conditions_excluded_from_queue` (+ 5 more defence-in-depth tests) |
| Protection overrides every rule | `test_decision_engine.py::test_protection_overrides_every_combination` (all 64 combinations) |
| No profile photo alone → insufficient evidence | `test_suspicion.py::test_no_profile_photo_alone_is_insufficient_evidence`, `test_all_weak_signals_never_make_an_account_suspicious` |
| Review: approve/reject/skip/protect/complete/history | `test_review.py` (9 tests incl. persistence across restart) |
| Browser launches / profile opens / navigation / failure | `test_browser.py` (5 real-browser + 6 unit tests incl. HTTP status and login-wall detection) |
| Observation templates, required age | `test_ui.py::test_template_*`, `test_seen_row_without_age_is_refused` |
| Run mode (assisted manual cleanup) | `test_cleanup_run.py` (state machine, soft limit, today's count); `test_ui.py::test_run_mode_*` (confirm/skip/protect, 404 auto-skip, login-wall pause, failure streak pause, stale-state skip, soft-limit stop, empty list) |
| Database: versioning, constraints, rollback, backup/restore, delete-all | `test_database.py` |
| UI pages render, review flow, import flow, filters | `test_ui.py` (pytest-qt) |
| Demo mode isolation | `test_ui.py::test_cli_bootstrap_demo_and_real_are_separate`, `test_observations_and_demo.py::test_demo_seed_runs_real_pipeline` |

## Fixtures
All fixtures are synthetic and generated in code (`tests/conftest.py`, `app/services/demo.py`).
No real export or real username is stored in the repository.

## Manual test checklist (before a release)
- [ ] `python -m app --demo`: every page loads, the dashboard numbers match the tables
- [x] Import a real export ZIP (locally, never committed): the counts match Instagram
- [ ] Browser Review: launch, open a profile, next/previous, close the window, then open again
- [ ] Approve, unfollow manually on Instagram, confirm, and check that it appears in Cleanup History
- [ ] **Live instagram.com (owner, logged in in InstaClean's browser):** open 5 profiles with
      Browser Review; open a deleted or misspelled username and note whether Run mode
      auto-skips it (HTTP 404) or you need F; log out and check that Run mode pauses with
      "log in"
- [ ] Run mode on 3+ approved accounts: Space / S / P / F / R / Esc each do what the button says;
      the dashboard updates live; the summary appears in the status bar
- [ ] Backup, delete all data, restore
- [ ] Built `InstaClean.exe` starts on a machine without Python
