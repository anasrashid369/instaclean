# InstaClean

**Local-first Windows desktop app for Instagram account intelligence and user-controlled cleanup.**

InstaClean imports Instagram's official *Download Your Information* export, shows who doesn't
follow you back, classifies activity from evidence you actually observed (posts, Reels **and**
Stories), flags spam-like accounts with explainable indicators, and guides you through a
review workflow, while **you** stay in control of every unfollow.

> ⚠️ InstaClean never unfollows anyone, never logs in for you, never scrapes, and never touches
> Instagram's private APIs. It is an analysis and to-do tool. You perform any unfollow yourself
> on Instagram.

<!-- Screenshots are from demo mode only (python -m app --demo): synthetic data. -->
| Dashboard | Review Center | Browser Review |
|---|---|---|
| ![Dashboard](docs/screenshots/dashboard.png) | ![Review Center](docs/screenshots/review.png) | ![Browser Review](docs/screenshots/browser.png) |
| **Non-Followers** | **Pending Requests** | **Changes** |
| ![Non-Followers](docs/screenshots/non_followers.png) | ![Pending Requests](docs/screenshots/pending.png) | ![Changes](docs/screenshots/changes.png) |
| **Protected Accounts** | **Import Data** | |
| ![Protected Accounts](docs/screenshots/protected.png) | ![Import Data](docs/screenshots/import.png) | |

## Features

- **Official export import**: ZIP (read in place, never extracted), extracted folder,
  or individual JSON/HTML files. Handles 2024+, older and legacy (`connections.json`) export
  layouts, multi-page follower files, HTML follow dates, duplicates, invalid records and your
  own username. Import history and re-import
  snapshots are included.
- **Non-follower detection**: Following − Followers with consistent username normalization,
  plus search, filters, sorting and CSV export.
- **Evidence-based activity analysis**: posts, Reels and Stories are evaluated independently.
  A Story from 2 days ago makes an account *recently active* even if its last photo is a year
  old. Missing data is never treated as inactivity, and no "last active" dates are invented.
  Configurable threshold (default 30 days).
- **Suspicious-account assessment**: explainable scoring (spam bio language, URL shorteners,
  raw-IP and abused-TLD links, reviewer-observed patterns). It is kept separate from activity.
  A missing photo, few followers or no posts are never enough on their own.
- **Protected accounts**: a permanent whitelist with reasons, notes, search, bulk import and
  export. It is enforced in the decision engine, in the queue query and in every review action.
- **Deterministic decision engine**: categories are *Non-follower*, *Potentially inactive*,
  *Both*, *Potentially suspicious*, *Recently active*, *Insufficient evidence* and *Protected*,
  each with written reasons.
- **Review Center**: approve, reject, skip, protect, or return an account to the queue.
  Approval is only a to-do item. The account moves to "completed" only after you confirm you
  unfollowed it yourself.
- **Browser Review**: a visible Edge/Chrome window (Playwright) that steps through
  profiles while you record what you see. It only navigates: it never clicks, types or reads
  page content.
- **Fast observation entry**: quick-fill templates (Alt+1–4) and keyboard navigation
  (Alt+←/→, Ctrl+O, Ctrl+S, Ctrl+Enter). A "Seen" row can't be saved without the age you saw.
- **Run mode (assisted manual cleanup)**: a small always-on-top panel steps through your
  approved list. InstaClean opens each profile, **you** click Following → Unfollow on
  Instagram, then press `Space`, and the next profile opens. `S` skips, `P` protects, `F`
  marks a profile that won't open, and `Esc` stops. It shows live progress and pace, warns at a
  configurable daily soft limit, skips profiles that return an HTTP error, and pauses on a login
  or checkpoint page. It never clicks anything on Instagram.
- **Changes between imports**: who followed or unfollowed you, and whom you followed or
  unfollowed, since your previous data download.
- **Unverifiable filter**: non-followers you checked that are private with nothing visible.
  It's labelled honestly as "can't verify", not as bot or inactive, so you can decide quickly.
- **Pending follow requests**: every request you sent that hasn't been accepted, newest first,
  with how long it has been waiting. Open each profile, cancel it on Instagram yourself, then
  press `Ctrl+Enter` to mark it and move to the next one.
- **Cleanup history and review log**: a full audit trail, exportable to CSV.
- **Local data management**: backup and restore, delete all data, privacy-conscious logs.
- **Demo mode**: a separate synthetic dataset that runs through the real import pipeline.
- **Designed interface**: a dark-first design system with tokens, Inter and Lucide icons, an
  evidence-first account detail panel, undo for reversible actions, keyboard shortcuts
  throughout, and layouts checked at 1280×720 to 1920×1080. See
  [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md), [UI_UX_GUIDELINES.md](UI_UX_GUIDELINES.md) and
  [VISUAL_QA.md](VISUAL_QA.md).

## Architecture

```
app/
  core/        enums, errors, settings, username normalization, validated input schemas
  importers/   safe export sources (zip/dir/files) + tolerant JSON/HTML parser
  database/    SQLAlchemy models, sessions, schema migrations, backup/restore
  services/    pure engines (activity, suspicion, decision) + transactional services
  browser/     Playwright controller on a worker thread, URL policy, review navigator
  ui/          PySide6 main window, pages, components; theme.py holds every design token
assets/        Inter font, Lucide icons (with licences), app icon
tools/         screenshots.py: renders every screen from demo data for visual QA
tests/         unit, integration, pytest-qt UI and optional real-browser tests
```

The critical logic (activity, suspicion and decisions) is pure, deterministic functions, so it
can be tested exhaustively. See [PROJECT_ARCHITECTURE.md](PROJECT_ARCHITECTURE.md) for the data
flow, schema and safety rules.

## Tech stack

Python 3.11+ (3.12 recommended) · PySide6 · SQLAlchemy 2 + SQLite · Pydantic 2 · Playwright ·
pytest + pytest-qt · Ruff · PyInstaller

## Installation (from source, Windows)

```powershell
git clone https://github.com/anasrashid369/instaclean.git
cd instaclean
py -3.12 -m venv .venv        # or: python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

Browser Review uses your installed **Microsoft Edge** by default. To use Playwright's bundled
Chromium instead, run `python -m playwright install chromium` and choose it in Settings.

## Usage

```powershell
python -m app            # your real data (stored in .\data, git-ignored)
python -m app --demo     # synthetic demo data in .\data\demo
python -m app --demo --reset-demo
```

1. **Get your export.** In Instagram go to *Accounts Center → Your information and
   permissions → Download your information*. Select *Followers and following* and choose
   format **JSON**.
2. **Import Data.** Select the downloaded ZIP.
3. **Non-Followers / Following.** Explore, filter and export.
4. **Browser Review or Activity Analysis.** Open profiles and record what you see: the age of
   the newest post, Reel and Story, or "none visible", plus an optional profile review.
5. **Review Center.** Approve, reject, skip or protect each recommendation.
6. **Unfollow manually** on Instagram, then confirm it in InstaClean. For a long list, use
   **Browser Review → Run mode**: about 3–5 seconds per account, and every unfollow is still
   your own click on Instagram.
7. **Cleanup History** keeps the record.
8. **Pending Requests.** Work through follow requests you sent that were never accepted,
   newest first: `Ctrl+O` opens the profile, you cancel on Instagram, `Ctrl+Enter` marks it
   and moves on.
9. **Changes.** Every week or two, request a new data download and import it. The Changes
   page shows who followed or unfollowed you since the previous import.

## Demo

`python -m app --demo` generates around 120 synthetic accounts (all named `demo.*`). It writes
them as an Instagram-format ZIP and imports it through the production importer. It then adds
synthetic observations, protected accounts and review history. In demo mode, Browser Review
opens local synthetic pages and never instagram.com.

## Security and privacy

- Everything stays on your machine. There is no account, no telemetry and no network calls
  except the pages you open yourself in Browser Review.
- No password collection, no cookie or session extraction, and no private API use.
- ZIP files are read in memory with path-traversal, size, entry-count and zip-bomb guards.
- Import history stores file names, not full paths. Logs contain counts and error types, and
  @handles and profile URLs are redacted.
- CSV exports neutralize spreadsheet formula injection.
- **Settings → Delete all data** wipes every record and the browser profile.
- The optional persistent browser profile lets you stay logged in inside InstaClean's own
  browser window. It is stored locally under the data folder and InstaClean never reads it.

## Testing

```powershell
pytest                     # all tests; real-browser tests skip if no browser is available
pytest -m "not browser"    # skip real-browser tests
ruff check .
python tools/screenshots.py qa-shots --empty --dialogs   # visual QA renders (demo data)
```

See [TESTING.md](TESTING.md) and [VISUAL_QA.md](VISUAL_QA.md).

## Building the Windows executable

```powershell
pyinstaller --noconfirm instaclean.spec
# → dist\InstaClean\InstaClean.exe   (data stored in %LOCALAPPDATA%\InstaClean)
```

## Known limitations

- The Following count can be higher than the one on your Instagram profile: the export still
  lists accounts that were later deactivated or deleted, and the file doesn't say which.
- Instagram doesn't expose last-login data. Activity reflects only the content you observed.
- Observations are entered manually during review. Automated profile scraping is deliberately
  out of scope (Instagram's Terms prohibit it).
- HTML exports: follow dates are read only when printed in English (e.g. "Feb 12, 2023,
  10:21 PM") and carry no timezone, so they are approximate. Other dates are left unknown and
  reported as a warning. JSON is recommended.
- Instagram may require login, or may limit heavy browsing. InstaClean doesn't work around this.
- Export formats change without notice. The parser is tolerant, but new variants may need
  updates.

## Roadmap

- Light theme (the tokens already support a second palette)
- Optional encrypted database at rest
- Signed installer (MSIX/Inno Setup)

## License

MIT. See [LICENSE](LICENSE).

Bundled third-party assets: [Inter](https://rsms.me/inter/) font, SIL Open Font License 1.1
(`assets/fonts/OFL-Inter.txt`). [Lucide](https://lucide.dev) icons, ISC License
(`assets/icons/LICENSE-lucide.txt`).
