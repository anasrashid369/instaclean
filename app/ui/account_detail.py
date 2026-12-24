"""Account detail panel shared by the account tables and the Review Center.

It separates, on purpose, three things that are easy to blur:
* *None visible*: you checked a content type and nothing was there (a check, not proof);
* *No recent activity*: dated content exists but all of it is old;
* *Insufficient evidence* / *Not checked*: nothing is known.
"""

from __future__ import annotations

import html
from collections.abc import Callable, Sequence

from PySide6.QtWidgets import QHBoxLayout, QPushButton, QTextBrowser, QVBoxLayout, QWidget

from app.core.enums import ContentType, label
from app.services.query_service import AccountRow
from app.ui.status import ACTIVITY_TONE, CATEGORY_TONE, QUALITY_TONE
from app.ui.theme import HTML_CSS, TONES, T, icon
from app.ui.widgets import fmt_age, fmt_datetime

_TONE_CLASS = {"positive": "pos", "warning": "warn", "danger": "bad", "info": "info",
               "neutral": "muted", "none": "muted"}


def _e(s: object) -> str:
    return html.escape(str(s))


def _status(text: str, tone: str) -> str:
    mark = "○" if tone == "none" else "●"
    return (f"<span style='color:{TONES.get(tone, T.text_2)}'>{mark}</span> "
            f"<span class='{_TONE_CLASS.get(tone, 'muted')}'>{_e(text)}</span>")


def _reasons(items: list[str]) -> str:
    items = [i.strip(" •") for i in items if i.strip(" •")]
    if not items:
        return ""
    return "<ul>" + "".join(f"<li>{_e(i)}</li>" for i in items) + "</ul>"


def detail_html(row: AccountRow, observations: list, history: list) -> str:  # type: ignore[type-arg]
    rel_you = "You follow this account" if row.is_following else "You don't follow this account"
    rel_them = "it follows you back" if row.is_follower else "it doesn't follow you back"
    prot = (" · " + _status("Protected: never recommended", "info")) if row.protected else ""
    parts = [f"<style>{HTML_CSS}</style>",
             f"<h3>@{_e(row.username)}</h3>",
             f"<p class='muted'>{rel_you}; {rel_them}.{prot}</p>"]

    # Evidence per content type: latest observation of each
    latest: dict[str, object] = {}
    for o in observations:  # newest first
        latest.setdefault(o.content_type, o)
    rows = []
    for ct in (ContentType.POST, ContentType.REEL, ContentType.STORY):
        o = latest.get(ct.value)
        if o is None:
            cell = "<span class='meta'>Not checked</span>"
        elif o.evidence == "content_seen":
            cell = (f"Newest seen <b>{_e(fmt_age(o.content_at))}</b>"
                    f" <span class='meta'>· checked {_e(fmt_age(o.observed_at))} · "
                    f"{_e(label(o.confidence).lower())} confidence</span>")
        else:
            cell = (f"<span class='muted'>None visible</span> <span class='meta'>· checked "
                    f"{_e(fmt_age(o.observed_at))} (a check, not proof of inactivity)</span>")
        rows.append(f"<tr><td class='muted'>{_e(label(ct))}</td><td>{cell}</td></tr>")
    parts.append("<h4>ACTIVITY EVIDENCE</h4><table>" + "".join(rows) + "</table>")
    conf = f" · {label(row.activity_confidence).lower()} confidence" \
        if row.activity_confidence else ""
    act_tone = ACTIVITY_TONE.get(row.activity_status, "none")
    parts.append(f"<p>{_status(label(row.activity_status), act_tone)}"
                 f"<span class='meta'>{_e(conf)}</span></p>{_reasons(row.activity_reasons)}")

    parts.append("<h4>ACCOUNT QUALITY</h4>")
    q_tone = QUALITY_TONE.get(row.suspicion_level, "none")
    parts.append(f"<p>{_status(label(row.suspicion_level), q_tone)}"
                 f" <span class='meta'>score {row.suspicion_score:g}</span></p>"
                 f"{_reasons(row.suspicion_reasons)}")
    if row.profile_observed_at:
        parts.append(f"<p class='meta'>Profile seen: {_e(row.profile_summary())} · reviewed "
                     f"{_e(fmt_datetime(row.profile_observed_at))}</p>")

    parts.append("<h4>RECOMMENDATION</h4>")
    parts.append(f"<p>{_status(label(row.category), CATEGORY_TONE.get(row.category, 'none'))}"
                 f" <span class='meta'>· review: {_e(label(row.review_state).lower())}</span></p>"
                 f"{_reasons(row.recommendation_reasons)}")

    parts.append("<h4>REVIEW HISTORY</h4>")
    if history:
        items = "".join(
            f"<tr><td class='meta'>{_e(fmt_datetime(h.created_at))}</td>"
            f"<td>{_e(h.action.capitalize())}"
            + (f" <span class='meta'>· {_e(h.note)}</span>" if h.note else "") + "</td></tr>"
            for h in history[:8])
        parts.append(f"<table>{items}</table>")
    else:
        parts.append("<p class='meta'>No review actions yet.</p>")
    return "".join(parts)


class AccountDetail(QWidget):
    """Text panel plus optional actions; ``show_row(None)`` shows a neutral placeholder."""

    def __init__(self, ctx, actions: Sequence[tuple[str, str, Callable[[], None]]] = (),  # type: ignore[no-untyped-def]
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.ctx = ctx
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        self.view.setMinimumWidth(300)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(T.s2)
        lay.addWidget(self.view, 1)
        self.buttons: dict[str, QPushButton] = {}
        if actions:
            row = QHBoxLayout()
            row.setSpacing(T.s2)
            for text, icon_name, fn in actions:
                b = QPushButton(text)
                b.setIcon(icon(icon_name, T.text_2))
                b.clicked.connect(fn)
                row.addWidget(b)
                self.buttons[text] = b
            row.addStretch(1)
            lay.addLayout(row)
        self.show_row(None)

    def show_row(self, row: AccountRow | None, empty_text: str | None = None) -> None:
        for b in self.buttons.values():
            b.setEnabled(row is not None)
        if row is None:
            text = empty_text or ("Select an account to see its evidence, assessment and "
                                  "review history.")
            self.view.setHtml(f"<style>{HTML_CSS}</style><p class='meta'>{_e(text)}</p>")
            return
        obs = self.ctx.observations.list_for(row.id)
        hist = self.ctx.reviews.review_history(row.id, limit=20)
        self.view.setHtml(detail_html(row, obs, hist))
