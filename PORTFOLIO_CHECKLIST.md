# Portfolio Checklist

## Repository hygiene (must all be ✅ before `git push`)
- [x] `.gitignore` excludes `data/`, `exports/`, `*.sqlite3`, browser profiles, `.env`, `dist/`, `build/`
- [x] Tests use synthetic fixtures only
- [x] Demo mode uses `demo.*` synthetic usernames in a separate database
- [x] Run `git status` and confirm no `.sqlite3`, `.zip`, `data/` or `exports/` files are staged (checked 2026-12-24: real DB, logs and browser profile are ignored)
- [x] Screenshots taken **from demo mode only** and saved in `docs/screenshots/`
- [ ] LICENSE (MIT draft) approved by the owner

## Documentation
- [x] README: overview, features, architecture, stack, install, usage, demo, security,
      limitations, roadmap, testing, build
- [x] PROJECT_ARCHITECTURE.md
- [x] TESTING.md with requirement → test map
- [x] CHANGELOG.md
- [x] DEVELOPMENT_STATUS.md
- [x] docs/GITHUB.md: description, topics, commit plan, release notes draft
- [x] Screenshots embedded in README (6 pages)

## Quality gates
- [x] `pytest` green
- [x] `ruff check .` clean
- [x] PyInstaller build starts (`dist/InstaClean/InstaClean.exe --demo`)
- [x] Real export imported locally; counts match the export files
- [ ] Live instagram.com check (owner's login): checklist in TESTING.md

## GitHub settings (manual, in the web UI)
- [ ] Description and topics from docs/GITHUB.md
- [ ] Tag `v1.0.0` and GitHub release with `InstaClean-1.0.0-win64.zip` and `docs/RELEASE_NOTES_v1.0.0.md`
