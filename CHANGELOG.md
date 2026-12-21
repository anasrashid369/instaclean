# Changelog

All notable changes are documented here. Format: [Keep a Changelog](https://keepachangelog.com/).

## [Unreleased]

## [0.1.0] - in progress (target 2026-12-25)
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
