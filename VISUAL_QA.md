# Visual QA

How InstaClean's screens are checked, and what the v1.1.0 design pass found and fixed.
Related: [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md) and [UI_UX_GUIDELINES.md](UI_UX_GUIDELINES.md).

## Method

Every screen is rendered from **synthetic demo data** (never real data) at four window sizes
and reviewed as images. A fresh, empty install is rendered too, along with the secondary
windows:

```powershell
$env:QT_QPA_PLATFORM = "offscreen"; $env:QT_QPA_FONTDIR = "C:/Windows/Fonts"
python tools/screenshots.py qa-shots --empty --dialogs
# sizes default to 1280x720,1366x768,1600x900,1920x1080; use --pages to limit
```

Output goes to the folder you name. Don't commit QA shots. The README images in
`docs/screenshots/` are the 1366×768 renders of the same tool.

Behaviour that a picture can't show (undo, shortcuts, enabled states, Esc) is covered by
pytest-qt tests in [`tests/test_ui.py`](tests/test_ui.py).

## Checklist per screen

- [ ] Title, subtitle and actions follow the page anatomy (UI_UX_GUIDELINES.md → Page layout)
- [ ] Nothing clips or truncates button labels at 1280×720. Tables scroll instead of squeezing
- [ ] Spacing uses the 4-px scale, and edges align with the header and toolbar
- [ ] Colour appears only where it means something (primary action, status markers)
- [ ] Uncertain states use the hollow marker and cautious wording
- [ ] The empty state has an icon, a specific title and a next step
- [ ] Actions that need a selection are disabled without one
- [ ] Focus is visible when tabbing. Shortcuts are listed in tooltips
- [ ] Demo mode is labelled, and no real usernames or paths appear in shared images

## Results: v1.1.0 design pass (2026-12-24)

All 13 pages were checked at 1280×720, 1366×768, 1600×900 and 1920×1080 (52 renders), plus
the empty install, the observation dialog and the Run mode window.

### Issues found and fixed

| Screen | Problem | Fix |
|---|---|---|
| Browser Review | The observation form clipped on the right at 1280 and 1366 (it needed 703 px) | Profile counts stacked one per row (form needs 455 px), and the form column has a minimum width while the detail panel gives way |
| Browser Review | The decision buttons truncated ("Approv", "I unfollowe") at 1280 | Removed the redundant "Decision" label, and the left column now takes the button row's natural width. Tooltips explain each decision |
| Browser Review | Empty list crashed the detail panel (`setHtml` on the new widget) | `AccountDetail.show_row(None, text)` shows an empty-state message |
| Browser Review | "Save observation" was enabled with no account | Disabled until an account is loaded |
| Browser Review | Browser state was plain grey text, so running and error looked alike | Toned marker plus text for idle, launching, opening, running and error states. Launch is disabled while launching |
| Review Center | Approve, Keep, Skip, Protect and Review profile were enabled with an empty queue | Each action bar follows its table's selection |
| Non-Followers | Columns overflowed even at 1920, cutting off "Review" | Trimmed widths, and dropped the on-screen "Protected" column, which duplicated "Recommendation: Protected" (CSV export keeps it) |
| Protected Accounts | Unstyled button row, no icons, no undo, no context menu | Header actions (Paste list, Import file), a Protect button disabled until there is input, edit of reason and note, Remove (Delete key) with confirmation and Undo, and a context menu |
| Changes, Pending, History | Generic "Nothing here yet" titles | Specific titles ("No changes yet", "No pending requests", …) |
| Observation dialog | 1053 px tall: squeezed on 768-px screens, so the Bio field collapsed | The form scrolls, the dialog is capped at 90% of the screen, and Save and Cancel stay visible |
| Observation dialog | "Observed" checkboxes rendered as broken `\| \|` glyphs | Checkbox minimum height plus a disabled-indicator style |
| Run mode window | White background with invisible text (a top-level `QWidget` isn't covered by the window stylesheet rule) | `#runWindow` styled background |
| Dashboard | Breakdown bars misaligned; default underlined blue links | Fixed label column; themed links |
| Tabs | A stray base line under document-mode tabs | `QTabBar { qproperty-drawBase: 0 }` |
| Import history | Count read "2 accounts" | Count noun is configurable ("2 imports") |
| Global | Muted text measured 3.9:1 on panels (below WCAG AA) | `muted` lightened to `#808A92` (4.7:1) |
| Global | Some stylesheet colours were raw hex values outside the token set | Promoted to named tokens. No hex literals remain outside `Tokens` |
| Search fields | Esc did nothing | Esc clears. A second Esc returns focus to the table |

### Known, accepted

- At 1280–1600 px wide, account tables with seven or more columns scroll horizontally next to
  the detail panel. The panel is resizable (splitter), and columns are user-resizable.
- The offscreen renderer has no window chrome, so the title bar (which shows "DEMO MODE" in
  demo mode) isn't in the images.
- Native file dialogs and message boxes use the system style with the app palette, and aren't
  part of the screenshot set.

## Before release

1. `pytest` (all tests, including real-browser ones), then `ruff check .`
2. `python tools/screenshots.py qa-shots --empty --dialogs`, then review every image against the
   checklist above
3. Copy the 1366×768 renders of the README pages to `docs/screenshots/`
4. Build the exe (`pyinstaller --noconfirm instaclean.spec`) and launch it once with `--demo`
