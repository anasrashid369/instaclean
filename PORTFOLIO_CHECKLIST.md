# Portfolio Checklist

## Repository hygiene (must all be ✅ before `git push`)
- [x] `.gitignore` excludes `data/`, `exports/`, `*.sqlite3`, browser profiles, `.env`, `dist/`, `build/`
- [x] Tests use synthetic fixtures only
- [x] Demo mode uses `demo.*` synthetic usernames in a separate database
- [x] Run `git status` and confirm no `.sqlite3`, `.zip`, `data/` or `exports/` files are staged (checked 2026-12-24: real DB, logs and browser profile are ignored)
- [x] Screenshots taken **from demo mode only** and saved in `docs/screenshots/`
- [x] LICENSE (MIT) approved by the owner (2026-12-24)

## Documentation
- [x] README: overview, features, architecture, stack, install, usage, demo, security,
      limitations, roadmap, testing, build
- [x] PROJECT_ARCHITECTURE.md
- [x] TESTING.md with requirement → test map
- [x] CHANGELOG.md
- [x] DEVELOPMENT_STATUS.md
- [x] docs/GITHUB.md: description, topics, release instructions
- [x] Screenshots embedded in README (8 pages)
- [x] DESIGN_SYSTEM.md, UI_UX_GUIDELINES.md, VISUAL_QA.md
- [x] Third-party asset licences credited (Inter OFL, Lucide ISC) and shipped next to the assets

## Quality gates
- [x] `pytest` green
- [x] `ruff check .` clean
- [x] PyInstaller build starts (`dist/InstaClean/InstaClean.exe --demo`), with fonts, icons and app icon bundled
- [x] Visual QA at 1280×720, 1366×768, 1600×900, 1920×1080 (VISUAL_QA.md)
- [x] Real export imported locally; counts match the export files
- [ ] Live instagram.com check (owner's login): checklist in TESTING.md

## GitHub settings (manual, in the web UI)
- [ ] Description and topics from docs/GITHUB.md
- [x] Tag `v1.0.0` and GitHub release with `InstaClean-1.0.0-win64.zip` (verified 2026-12-24)
- [ ] Tag `v1.1.0` and GitHub release with `InstaClean-1.1.0-win64.zip` and `docs/RELEASE_NOTES_v1.1.0.md`
