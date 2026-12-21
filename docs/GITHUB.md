# GitHub Publishing Kit

## Repository description (≤ 350 chars)
> Local-first Windows desktop app that analyses your official Instagram data export: who doesn't
> follow back, evidence-based activity (posts, Reels, Stories), explainable spam signals and a
> protected whitelist, with a human-in-the-loop review workflow. No scraping, no automation of
> unfollows. Python · PySide6 · SQLite · Playwright.

## Suggested topics
`python` `pyside6` `qt` `desktop-app` `windows` `sqlite` `sqlalchemy` `pydantic` `playwright`
`instagram` `data-export` `privacy` `local-first` `pytest` `pyinstaller`

## Commit plan (one commit per day, conventional commits)

| Day | Suggested message |
|---|---|
| Mon 21 Dec | `feat: project foundation, database, importer, analysis engines and desktop UI` |
| Tue 22 Dec | `feat(import): harden export parsing for additional layouts` |
| Wed 23 Dec | `feat(browser): improve browser-assisted review workflow` |
| Thu 24 Dec | `fix(ui): usability fixes from integration testing` |
| Fri 25 Dec | `docs: release notes, screenshots and packaging for v0.1.0` |

(Later days are placeholders: adjust them to what actually changed.)

## Release notes draft: v0.1.0

**InstaClean 0.1.0: first public MVP**

InstaClean is a local-first desktop app for understanding your Instagram following and cleaning
it up, with you in control of every action.

Highlights
- Imports Instagram's official *Download Your Information* export (ZIP, folder, JSON, HTML)
- Non-follower detection with search, filters and CSV export
- Evidence-based activity classification: Posts, Reels and Stories evaluated independently;
  missing data is never treated as inactivity
- Explainable suspicious-account assessment that never flags accounts merely for having no
  photo or few followers
- Permanent protected-account whitelist, enforced at every layer
- Review Center: approve, reject, skip, protect, and confirm manual unfollows
- Browser Review: a visible browser that navigates between profiles (no clicking, no scraping)
- Cleanup history, review log, backup and restore, delete all data
- Demo mode with synthetic data

What InstaClean does **not** do
Automated unfollowing, scraping, private API calls, session/cookie access, CAPTCHA or
rate-limit circumvention.

Known limitations
See the README section "Known limitations".

Download
`InstaClean-0.1.0-win64.zip`: unzip and run `InstaClean.exe` (uses installed Microsoft Edge
for Browser Review).
