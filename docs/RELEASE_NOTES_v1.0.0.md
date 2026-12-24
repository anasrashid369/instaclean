# InstaClean 1.0.0

First public release of InstaClean, a local-first Windows desktop app that helps you understand
your Instagram following and clean it up. You stay in control of every action.

## Highlights
- **Import** Instagram's official *Download Your Information* export: ZIP, folder, JSON or
  HTML, including older layouts. The ZIP is read in place with safety checks.
- **Non-followers** with search, filters and CSV export.
- **Evidence-based activity:** Posts, Reels and Stories are evaluated separately. Missing
  data is never treated as inactivity, and dates are never guessed.
- **Explainable account quality:** a missing photo, few followers or no posts are never
  enough on their own to call an account suspicious.
- **Unverifiable filter** for private accounts with nothing visible. They're labelled "can't
  verify", not bot or inactive.
- **Protected accounts:** a permanent whitelist, enforced at every layer.
- **Review Center:** approve, reject, skip, protect and confirm manual unfollows.
  Approving an account never unfollows it.
- **Browser Review:** a visible browser that opens profiles while you record what you see,
  with quick-fill templates and keyboard shortcuts.
- **Run mode:** step through your approved list at a few seconds per account. Every unfollow
  is your own click on Instagram.
- **Pending Requests:** follow requests you sent that were never accepted, newest first.
- **Changes:** who followed or unfollowed you since your previous import.
- Cleanup history, review log, backup and restore, delete all data, and a demo mode with
  synthetic data.

## What InstaClean does not do
Automated unfollowing, scraping, private API calls, password collection, session or cookie
access, or getting around CAPTCHAs and rate limits.

## Download
`InstaClean-1.0.0-win64.zip`: unzip it and run `InstaClean.exe`. Windows 10/11, 64-bit.
Browser Review uses your installed Microsoft Edge (or Chrome, chosen in Settings). Your data is
stored in `%LOCALAPPDATA%\InstaClean`.

The executable is not code-signed, so Windows SmartScreen may warn on first launch.

## Known limitations
See [README, Known limitations](../README.md#known-limitations). In short:
- Instagram doesn't expose last-login data.
- Observations are entered by you.
- The Following count can be higher than your profile's, because the export still lists
  accounts that were later deactivated.

## Quality
- 168 automated tests (unit, integration, UI and real-browser tests on local pages); `ruff`
  is clean.
- Verified against a real export: the counts match the export's files exactly.
