# InstaClean Design System

The visual language of InstaClean: what each token is for and how the parts fit together.
The code is the source of truth. All values live in [`app/ui/theme.py`](app/ui/theme.py)
(`Tokens`, `TONES`, `build_stylesheet`). No other UI module contains a colour, font size or
stylesheet: widgets set an `objectName`, use a token from `T`, or call one of the helpers below.

Principles:

1. **Dark-first and quiet.** Neutral surfaces carry the content. Colour marks meaning, not
   decoration.
2. **Evidence before verdicts.** Uncertain information never looks like a confirmed result
   (see [Status markers](#status-markers)).
3. **Dense but calm.** This is a working tool for long lists. It uses compact rows, a
   restrained type scale, and dividers rather than boxes.
4. **One way to do each thing.** Every button, table, empty state and notification comes from
   the same component.

## Colour tokens

| Token | Value | Use |
|---|---|---|
| `bg` | `#111315` | Window and page background |
| `sidebar` | `#15181B` | Navigation sidebar |
| `surface` | `#1B1F23` | Panels, tables, metric strips, inputs |
| `surface_2` | `#22272B` | Default buttons, table headers, raised elements |
| `surface_hover` | `#262C31` | Hovered buttons and navigation items |
| `selection` | `#28323A` | Selected table rows and the active navigation item |
| `row_hover` | `#20252A` | Hovered table rows (lighter than selection, so the two never look alike) |
| `text` | `#F1F3F4` | Primary text |
| `text_2` | `#9AA3AA` | Secondary text, icons on neutral buttons |
| `muted` | `#808A92` | Meta text, placeholders, section labels, "none" markers |
| `border` | `#30363B` | Control and panel borders |
| `border_soft` | `#252A2F` | Row dividers, internal separators |
| `border_hover` / `border_strong` | `#3A4147` / `#4A5259` | Hovered controls, scrollbar handles, checkbox outlines |
| `accent` | `#65C995` | **Meaningful actions and positive statuses only**: the one primary button in a region, "Recently active", success |
| `accent_hover` / `accent_pressed` | `#78D4A5` / `#55B583` | Primary button states |
| `on_accent` | `#0D1A13` | Text and icons on accent |
| `warning` | `#E6B65C` | "Potentially inactive", partial imports, the demo-mode badge |
| `danger` | `#E47777` | Destructive actions, high suspicion, failed imports, errors |
| `info` | `#75A9E8` | Links, focus rings, "Approved (to do)", protected, informational notices |

The tinted fills (`notice_bg`, `warn_bg`, `danger_hover`, `accent_disabled_*`, …) are each
derived from their hue on `bg`. They exist only for semantic containers and disabled states.

Measured WCAG contrast ratios:

| Pair | Ratio |
|---|---|
| `text` on `bg` | 16.7:1 |
| `text_2` on `surface` | 6.5:1 |
| `muted` on `surface` / `bg` | 4.7:1 / 5.3:1 |
| `info` on `surface` | 6.8:1 |
| `danger` on `surface` | 5.7:1 |
| `on_accent` on `accent` | 8.8:1 |

All body and meta text passes WCAG AA (4.5:1). The original brief specified `#727C84` for
muted text. It measured 3.9:1 on panels, so it was lightened to `#808A92`.

## Typography

**Inter** (bundled, SIL OFL 1.1, in `assets/fonts/`). It falls back to **Segoe UI** if the
font can't be loaded. Base size is 13 px.

| Role | Token | Size / weight | Object name |
|---|---|---|---|
| Page title | `fs_title` | 24 px / 600 | `pageTitle` |
| Section heading | `fs_section` | 16 px / 600 | `sectionTitle` |
| Panel / card title | `fs_card` | 14 px / 600 | `cardTitle` |
| Body, table cells, controls | `fs_body` | 13 px / 400 | (default) |
| Meta, captions, hints | `fs_meta` | 12 px / 400 | `meta`, `muted` |
| Metric value | `fs_metric` | 22 px / 600, tabular figures | `metricValue` |

Headings are deliberately small: the largest text on any screen is 24 px. Section labels inside
the account detail panel use small capitals in `text_2`.

## Spacing and geometry

A 4-px scale: `s1` 4 · `s2` 8 · `s3` 12 · `s4` 16 · `s5` 24 · `s6` 32.

| Element | Value |
|---|---|
| Page margins | 28 left/right, 24 top, 16 bottom |
| Gap between page blocks | 12 (`s3`) |
| Gap between related controls | 8 (`s2`) |
| Table row height | 32 (`row_height`) |
| Control height | 30 (`control_height`) |
| Corner radius | 6 controls, 8 panels (`radius`, `radius_lg`) |
| Sidebar width | 216 |

## Icons

**Lucide** (ISC licence), shipped as SVG in `assets/icons/` together with its licence file.
Icons are rendered by QtSvg with the stroke colour substituted, so they always match the token
they sit next to:

```python
from app.ui.theme import T, icon
button.setIcon(icon("shield-check", T.text_2))     # neutral button
primary.setIcon(icon("check", T.on_accent))        # primary button
```

Rules: 16 px in buttons and navigation, 2 px stroke (Lucide's default). An icon accompanies a text label and
never replaces it. Every icon-bearing button also has a tooltip. No emoji are used as icons.

## Status markers

Status columns and the detail panel show a small dot before the label. The dot colour comes from
`TONES`, through mappings in [`app/ui/status.py`](app/ui/status.py):

| Tone | Marker | Examples |
|---|---|---|
| `positive` | filled green | Recently active, import succeeded, manual unfollow completed |
| `warning` | filled amber | Potentially inactive, potentially suspicious, partial import |
| `danger` | filled red | High suspicion, failed import |
| `info` | filled blue | Approved (to do), protected |
| `neutral` | filled grey | Non-follower, kept, normal-looking |
| `none` | **hollow ring** | Unknown, insufficient evidence, not checked |

The hollow ring is the key rule of the system: **"we don't know" never looks like a result.**
Colour is never the only signal. Every marker comes with a text label, and tables add header
tooltips that explain the column.

## Components

All components live in [`app/ui/widgets.py`](app/ui/widgets.py), apart from the account detail
panel ([`app/ui/account_detail.py`](app/ui/account_detail.py)).

| Component | Purpose |
|---|---|
| `page_header(title, subtitle, actions)` | Title, a one-line subtitle and right-aligned header actions. Used by every page through `Page`. |
| `TablePanel` | The standard data table: search, filter, count, CSV export, sorting, toned columns, context menu (`menu_provider`), empty state and multi-select. Rows are model-backed (virtualised by `QTableView`). |
| `Column` | Declarative column: value, display, width, tooltip, `tone`, `align_right`, `header_tip`. |
| `SearchField` | Search input with a leading icon and a clear button. Ctrl+F focuses it. |
| `EmptyState` | Icon, title, one or two sentences of guidance and an optional action. Never a bare "No data". |
| `MetricStrip` / `Metric` | A row of real numbers with a label and a short qualifier, separated by dividers rather than individual cards. |
| `Toast` | Bottom-right, non-modal confirmation of a completed action, with an optional **Undo**. Through `MainWindow.notify(text, tone, action)`. |
| `AccountDetail` | Evidence-first account panel: activity evidence per content type, assessments with confidence, recommendation, review history and quick actions. |
| `kbd(text)` | Inline keyboard-key badge used in instructions. |

### Buttons

| Variant | Object name | When |
|---|---|---|
| Default | (none) | Most actions |
| Primary | `primary` | The single main action of a region (Approve, Save observation, Import ZIP) |
| Danger | `danger` | Destructive actions; always followed by a confirmation |
| Ghost | `ghost` | Low-emphasis toolbar actions |
| Link | `link` | Inline navigation |

All buttons have hover, pressed, focus (a visible ring) and disabled styles. Actions that need
a selection are disabled until one exists.

## Brand

The mark is an accent rounded square with a dark check and a sweep line: "cleaned up,
verified". It is drawn in code in [`app/ui/branding.py`](app/ui/branding.py), which also writes
`assets/app.ico` (16–256 px) and `assets/app.png`:

```powershell
python -m app.ui.branding
```

Demo mode is always labelled: the sidebar shows a "Demo mode · synthetic data" badge and the
window title ends in "DEMO MODE". Demo data lives in its own `demo/` data folder and
database, never mixed with real data. Its accounts are all named `demo.*`.
