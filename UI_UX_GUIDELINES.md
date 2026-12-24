# InstaClean UI/UX Guidelines

How InstaClean behaves: navigation, layout, interaction patterns and wording. For tokens and
components, see [DESIGN_SYSTEM.md](DESIGN_SYSTEM.md). For how screens are checked, see
[VISUAL_QA.md](VISUAL_QA.md).

## Product rules that shape the UI

1. **The user performs every unfollow.** No control in InstaClean unfollows, likes or clicks
   anything on Instagram. *Approve* adds an account to a to-do list. *"I unfollowed them on
   Instagram…"* records something the user already did, after a confirmation. The two actions
   look different (blue "Approved (to do)" vs green "Completed"), sit on different tabs, and
   every screen where they appear repeats the rule in a notice.
2. **Uncertainty is shown as uncertainty.** "Unknown", "Insufficient evidence" and "Not checked"
   use a hollow marker. They are never phrased as findings (see [Wording](#wording)).
3. **Nothing is fake.** Every number on screen comes from the local database. There are no
   placeholder buttons, decorative charts or sample figures outside demo mode, which is always
   labelled.

## Navigation

- A fixed 216-px sidebar groups pages by task: **Overview** (Dashboard, Import Data),
  **Accounts** (Following, Non-Followers, Activity Analysis, Suspicious Accounts, Pending
  Requests, Changes), **Cleanup** (Review Center, Browser Review, Protected Accounts, Cleanup
  History) and **App** (Settings).
- **Ctrl+1 … Ctrl+9** open the first nine pages in sidebar order. The sidebar is also
  keyboard-navigable (arrow keys, Enter). Group headers can't be selected.
- Cross-links go straight to the relevant place: dashboard links open Pending Requests or
  Changes, and "Open in Browser Review" from any table jumps to that account.

## Page layout

Every page has the same anatomy, top to bottom:

1. **Header**: page title (24 px), one-line subtitle explaining what the page is for, and
   page-level actions on the right (e.g. *Import data*, *Paste list…*).
2. **Notice** (only where a safety rule applies): one line, info-tinted.
3. **Toolbar**: search, filter, count and *Export CSV*, in that order.
4. **Content**: a table, and on account lists a resizable **detail panel** on the right.
5. **Action bar**: actions for the current selection, the primary one first.

Use panels only to group related content (dashboard sections, form groups). Don't put every
element in a card. Tables sit directly on the page.

## Tables

- 32-px rows, row dividers instead of a grid, no zebra striping, sticky header, per-pixel
  scrolling, elided text with the full value in a tooltip.
- **Sorting**: click a header. Queues start in their service order (e.g. review priority)
  until the user sorts.
- **Search** matches usernames (and reason or note where relevant). **Ctrl+F** focuses it.
  **Esc** clears it, and a second **Esc** returns focus to the table.
- **Multi-select** with Shift/Ctrl. Actions report how many rows they affect
  ("Remove protection (3)…").
- **Context menu** on account rows: Open in Browser Review, Record observation, Protect,
  Remove protection…, Copy username(s).
- Status columns use a marker plus a label (see DESIGN_SYSTEM.md → Status markers), and every
  non-obvious column has a header tooltip.
- Counts read "53 accounts" or "12 of 53" while filtering, with thousands separators.
- CSV export writes the rows currently shown (search and filter applied) and adds a reasons
  column.

## Account detail panel

The detail panel separates three things that are easy to confuse:

| Shown as | Means |
|---|---|
| **Newest seen 12 days ago** · checked today · high confidence | The user observed dated content |
| **None visible** · checked today *(a check, not proof of inactivity)* | The user looked and saw nothing dated |
| **Not checked** | Nobody has looked yet |

Then come the activity status with its reasons, account quality with its score and indicators,
the recommendation, and the review history. Every assessment shows its confidence. Instagram
exposes no last-login data, and the panel says so instead of implying it.

## Review workflow

- **Review Center** tabs: *Queue · N*, *Approved · to unfollow · N*, *Decided*.
- Queue actions: **Approve (A)**, **Keep (K)**, **Skip (S)**, **Protect… (P)**, **Review
  profile (O)**. Single-key shortcuts work only while the queue table has focus, so typing in
  search never triggers them.
- After an action the selection moves to the next row in the same position, so a run of
  decisions needs no mouse.
- Every decision shows a toast with **Undo** (it returns the account to the queue).
- The *Approved* tab's primary action, **"I unfollowed them on Instagram…"**, always asks for
  confirmation and names the number of accounts.

## Browser Review

- A visible browser window that the user controls. The page shows the browser state with a
  marker:

  | State | Marker | Text |
  |---|---|---|
  | Idle | hollow | Browser not started… |
  | Launching | blue | Launching browser… (the Launch button is disabled meanwhile) |
  | Opening | blue | Opening @username… |
  | Running | green | Browser running (Edge). InstaClean only navigates. |
  | Error | red | Browser error, with a fix ("check that Edge or Chrome is installed"), plus a dialog with the details |

- Left: the account detail. Right: the observation form, which never clips. On narrow windows
  the detail panel gives way first.
- Keys: **Alt+← / Alt+→** previous and next, **Ctrl+O** open profile, **Alt+1–4** quick-fill
  templates, **Ctrl+S** save, **Ctrl+Enter** save and next.
- **Run mode** (approved list only) is a separate always-on-top panel: the user unfollows on
  Instagram, presses **Space** to confirm, and the next profile opens. **S** skips, **P**
  protects, **F** marks a profile that wouldn't open, and **Esc** stops. A daily pace warning
  is shown and is never enforced silently.

## Protected accounts (whitelist)

- Add by username, @handle or profile URL, with an optional reason and note. **Enter** in any
  field adds. *Protect* is disabled until a username is typed.
- *Paste list…* and *Import file…* (.txt/.csv, `username,reason,note`) report added, updated
  and skipped-invalid counts.
- Edit reason and note (double-click a row). **Remove protection…** (**Delete** key) always
  confirms, then offers **Undo**, which restores the reason and note.
- **Protect** is reachable from every account table's context menu and from the Review Center
  and Browser Review action bars.

## Feedback, confirmation and undo

| Situation | Pattern |
|---|---|
| Completed, reversible local action (approve, keep, skip, protect, unprotect, mark request cancelled) | Toast with **Undo** (about 8 s), plus a status-bar message |
| Completed, non-reversible or informational action (export, bulk import, add protection) | Toast without Undo |
| Form saves (observation) | Inline status next to the Save buttons |
| Destructive or real-world action (remove protection, "I unfollowed them", restore backup) | Confirmation dialog. **No** is the default, so **Enter** and **Esc** both cancel |
| Irreversible bulk deletion (delete all data) | The user must type `DELETE` |
| Long operation (import, browser launch) | Inline progress (indeterminate bar or state text). The UI thread never blocks |
| Failure | Inline error text with what to do next, plus a dialog with details for unexpected errors |

Toasts appear bottom-right, never take keyboard focus, and can be dismissed.

## States checklist

Every interactive element has: **default, hover, focus** (visible ring or border), **pressed,
disabled**. Every view that loads or lists data has: **loading** (where it can take time),
**empty** (with an icon, a specific title and what to do next), **error** (with a resolution),
and **success** feedback.

Actions that need a selection are disabled without one. Empty states differ by cause: "No
accounts awaiting review" is different from "No Instagram data imported yet".

## Wording

- Plain, specific and short. Sentence case for buttons and titles.
- A button names its action ("Remove protection…", not "OK"). An ellipsis means a dialog or a
  further step follows.
- Never state more than the evidence supports. Write "Potentially inactive", "No recent content
  observed", "Insufficient evidence" and "Can't verify". Never write "inactive account", "bot"
  or "dead".
- "Lost follower" always adds "or their account was deactivated or deleted".
- Never imply automation. Write "You unfollow it yourself on Instagram", never "Unfollowing…".

## Responsiveness

The minimum window is 1200×680. Layouts are checked at 1280×720, 1366×768, 1600×900 and
1920×1080. Rules:

- Tables scroll horizontally rather than squeezing columns below their minimum.
- Forms never clip. Their column gets at least the form's minimum width, and the side panel
  gives way.
- Action bars keep full labels. Nothing truncates button text.

## Accessibility

- Text meets WCAG AA contrast (measured values in DESIGN_SYSTEM.md).
- Colour is never the only signal: markers come with labels, and hollow vs filled markers
  separate uncertain from known states.
- Full keyboard operation: shortcuts above, tab order follows the visual order, and focus is
  always visible.
- Tooltips name the shortcut of every action that has one.

## Adding a new page

1. Subclass `Page`, set `title` and a one-line `subtitle`, and add it to `NAV` in
   `main_window.py` with a Lucide icon and a group.
2. Build lists with `TablePanel` and `Column` (give status columns a `tone`), and set
   `empty_title` and `empty_text`.
3. Call services through `self.ctx`, never the database directly. Run slow work off the UI
   thread with `run_background` or `watch_future`.
4. Report results with `self.win.notify(...)`, adding Undo where the action is reversible.
5. Don't use `setStyleSheet` or colour literals. Use object names and `T`.
6. Screenshot the page at the four sizes (VISUAL_QA.md) and add a pytest-qt test.
