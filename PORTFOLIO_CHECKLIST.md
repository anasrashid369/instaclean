# Portfolio Checklist

## Repository hygiene (must all be ✅ before `git push`)
- [x] `.gitignore` excludes `data/`, `exports/`, `*.sqlite3`, browser profiles, `.env`, `dist/`, `build/`
- [x] Tests use synthetic fixtures only
- [x] Demo mode uses `demo.*` synthetic usernames in a separate database
- [ ] Run `git status` and confirm no `.sqlite3`, `.zip`, `data/` or `exports/` files are staged
- [ ] Screenshots taken **from demo mode only** and saved in `docs/screenshots/`
- [ ] LICENSE (MIT draft) approved by the owner

## Documentation
- [x] README: overview, features, architecture, stack, install, usage, demo, security,
      limitations, roadmap, testing, build
- [x] PROJECT_ARCHITECTURE.md
- [x] TESTING.md with requirement → test map
- [x] CHANGELOG.md
- [x] DEVELOPMENT_STATUS.md
- [x] docs/GITHUB.md: description, topics, commit plan, release notes draft
- [ ] Screenshots embedded in README (`dashboard.png`, `review.png`, `browser.png`)

## Quality gates
- [x] `pytest` green
- [x] `ruff check .` clean
- [x] PyInstaller build starts (`dist/InstaClean/InstaClean.exe --demo`)
- [ ] Manual test checklist in TESTING.md completed with a real export (locally)

## GitHub settings (manual, in the web UI)
- [ ] Description and topics from docs/GITHUB.md
- [ ] Release v0.1.0 with the zipped `dist/InstaClean` folder attached (optional)
