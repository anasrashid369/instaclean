# InstaClean 1.1.0

A redesign of the interface. Analysis, privacy rules and your data are unchanged: the database
schema is the same, so you can upgrade in place.

## Highlights
- **New design system.** A calm dark interface with the Inter typeface and Lucide icons.
  Colour appears only where it means something. Uncertain information ("not checked",
  "insufficient evidence") uses a hollow marker, so it never looks like a result.
- **Account detail panel** next to every list. For each account it shows the newest Post, Reel
  and Story you observed, whether you checked and saw nothing (a check, not proof), or whether
  nobody has looked yet, along with confidence, reasons and review history.
- **Dashboard** with real numbers only, a recent-activity feed and an evidence overview.
- **Undo** for every reversible decision: approve, keep, skip, protect, remove protection and
  "request cancelled".
- **Faster review**: right-click menus on every table, single-key shortcuts in the Review
  Center (A, K, S, P, O), Ctrl+1–9 navigation, Ctrl+F search, Esc to clear.
- **Protected Accounts**: edit reason and note, remove with the Delete key, undo, paste or
  import lists.
- **Browser Review** shows the browser's state (starting, running, error with a fix) and fits
  1280-px screens.
- A new app icon.

Still true: InstaClean never unfollows anyone. Approving adds an account to your to-do list,
and you unfollow it yourself on Instagram.

## Download
`InstaClean-1.1.0-win64.zip`: unzip it and run `InstaClean.exe` (Windows 10/11, 64-bit). It
uses your existing data in `%LOCALAPPDATA%\InstaClean`. The executable isn't code-signed, so
Windows SmartScreen may warn on first launch.

## For developers
Design documentation: [DESIGN_SYSTEM.md](../DESIGN_SYSTEM.md),
[UI_UX_GUIDELINES.md](../UI_UX_GUIDELINES.md), [VISUAL_QA.md](../VISUAL_QA.md). The full list
of changes is in the [CHANGELOG](../CHANGELOG.md). 174 tests pass, including 5 real-browser
tests.
