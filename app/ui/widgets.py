"""Reusable UI building blocks: table model, filterable table panel, async bridge, formatting."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import (
    QAbstractTableModel,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPoint,
    QSortFilterProxyModel,
    Qt,
    QTimer,
    Signal,
    Slot,
)
from PySide6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import label
from app.ui.theme import TONES, T, dot, icon

SORT_ROLE = Qt.ItemDataRole.UserRole + 1
_EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="instaclean-task")

# ------------------------------------------------------------------ formatting


def fmt_date(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%Y-%m-%d") if dt else ""


def fmt_datetime(dt: datetime | None) -> str:
    return dt.astimezone().strftime("%Y-%m-%d %H:%M") if dt else ""


def fmt_age(dt: datetime | None) -> str:
    if dt is None:
        return "—"
    days = (datetime.now(UTC) - dt).days
    if days <= 0:
        return "today"
    return f"{days} day{'s' if days != 1 else ''} ago"


def yes_no(v: bool | None) -> str:
    return "" if v is None else ("Yes" if v else "No")


# ------------------------------------------------------------------ async bridge


class _Relay(QObject):
    finished = Signal(object)

    def __init__(self, parent: QObject, on_done: Callable[[Any], None],
                 on_error: Callable[[BaseException], None]) -> None:
        super().__init__(parent)
        self._on_done, self._on_error = on_done, on_error
        self.finished.connect(self._handle)

    @Slot(object)
    def _handle(self, fut: Future[Any]) -> None:
        try:
            exc = fut.exception()
            if exc is not None:
                self._on_error(exc)
            else:
                self._on_done(fut.result())
        finally:
            self.deleteLater()


def watch_future(parent: QObject, fut: Future[Any], on_done: Callable[[Any], None],
                 on_error: Callable[[BaseException], None]) -> None:
    """Deliver a Future's outcome on the Qt main thread."""
    relay = _Relay(parent, on_done, on_error)
    fut.add_done_callback(relay.finished.emit)


def run_background(parent: QObject, fn: Callable[[], Any], on_done: Callable[[Any], None],
                   on_error: Callable[[BaseException], None]) -> None:
    watch_future(parent, _EXECUTOR.submit(fn), on_done, on_error)


# ------------------------------------------------------------------ dialogs


def show_error(parent: QWidget, title: str, exc: BaseException | str) -> None:
    QMessageBox.warning(parent, title, str(exc))


def confirm(parent: QWidget, title: str, text: str) -> bool:
    return QMessageBox.question(
        parent, title, text,
        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        QMessageBox.StandardButton.No,
    ) == QMessageBox.StandardButton.Yes


def ask_save_csv(parent: QWidget, default_dir: Path, name: str) -> Path | None:
    path, _ = QFileDialog.getSaveFileName(
        parent, "Export CSV", str(default_dir / name), "CSV files (*.csv)"
    )
    return Path(path) if path else None


# ------------------------------------------------------------------ table model


@dataclass
class Column:
    header: str
    value: Callable[[Any], Any]
    display: Callable[[Any], str] | None = None
    tooltip: Callable[[Any], str] | None = None
    width: int | None = None
    #: status tone for a small marker before the text (see theme.TONES); None = no marker
    tone: Callable[[Any], str | None] | None = None
    align_right: bool = False
    header_tip: str | None = None


def labelled(attr: str) -> Column:
    return Column(attr, lambda r, a=attr: getattr(r, a), label)


class RecordTableModel(QAbstractTableModel):
    def __init__(self, columns: Sequence[Column], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.columns = list(columns)
        self.rows: list[Any] = []

    def set_rows(self, rows: Sequence[Any]) -> None:
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()

    def rowCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self, parent: QModelIndex | QPersistentModelIndex = QModelIndex()) -> int:  # noqa: B008
        return 0 if parent.isValid() else len(self.columns)

    def headerData(self, section: int, orientation: Qt.Orientation,
                   role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if orientation != Qt.Orientation.Horizontal:
            return None
        col = self.columns[section]
        if role == Qt.ItemDataRole.DisplayRole:
            return col.header
        if role == Qt.ItemDataRole.ToolTipRole:
            return col.header_tip
        if role == Qt.ItemDataRole.TextAlignmentRole:
            h = Qt.AlignmentFlag.AlignRight if col.align_right else Qt.AlignmentFlag.AlignLeft
            return int(h | Qt.AlignmentFlag.AlignVCenter)
        return None

    def data(self, index: QModelIndex | QPersistentModelIndex,
             role: int = Qt.ItemDataRole.DisplayRole) -> Any:
        if not index.isValid():
            return None
        row, col = self.rows[index.row()], self.columns[index.column()]
        if role == Qt.ItemDataRole.DisplayRole:
            v = col.value(row)
            if col.display:
                return col.display(v)
            if isinstance(v, datetime):
                return fmt_date(v)
            if isinstance(v, bool):
                return yes_no(v)
            return "" if v is None else str(v)
        if role == SORT_ROLE:
            v = col.value(row)
            if isinstance(v, datetime):
                return v.timestamp()
            return v
        if role == Qt.ItemDataRole.ToolTipRole and col.tooltip:
            return col.tooltip(row) or None
        if role == Qt.ItemDataRole.DecorationRole and col.tone:
            tone = col.tone(row)
            return dot(tone) if tone else None
        if role == Qt.ItemDataRole.TextAlignmentRole and col.align_right:
            return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return None

    def row_at(self, source_row: int) -> Any:
        return self.rows[source_row]


class FilterProxy(QSortFilterProxyModel):
    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.text = ""
        self.predicate: Callable[[Any], bool] | None = None
        self.search_fields: Callable[[Any], str] = lambda r: getattr(r, "username", "")
        self.setSortRole(SORT_ROLE)

    _UNSET: Any = object()

    def update_filter(self, *, text: Any = _UNSET, predicate: Any = _UNSET) -> None:
        # Qt >= 6.10 deprecates invalidateFilter() in favour of begin/endFilterChange().
        modern = hasattr(self, "beginFilterChange")
        if modern:
            self.beginFilterChange()
        if text is not self._UNSET:
            self.text = text
        if predicate is not self._UNSET:
            self.predicate = predicate
        if modern:
            self.endFilterChange()
        else:
            self.invalidateFilter()

    def filterAcceptsRow(self, source_row: int, parent: QModelIndex | QPersistentModelIndex
                         ) -> bool:
        model = self.sourceModel()
        assert isinstance(model, RecordTableModel)
        row = model.row_at(source_row)
        if self.predicate is not None and not self.predicate(row):
            return False
        return not self.text or self.text in self.search_fields(row).lower()

    def lessThan(self, left: QModelIndex | QPersistentModelIndex,
                 right: QModelIndex | QPersistentModelIndex) -> bool:
        a, b = left.data(SORT_ROLE), right.data(SORT_ROLE)
        if a is None or b is None:
            return a is None and b is not None
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


Filter = tuple[str, Callable[[Any], bool] | None]


class TablePanel(QWidget):
    """Search box + filter combo + sortable table + count + optional export."""

    selection_changed = Signal()
    activated = Signal(object)

    def __init__(self, columns: Sequence[Column], *, filters: Sequence[Filter] = (),
                 empty_text: str = "Nothing to show.",
                 empty_title: str = "Nothing here yet",
                 on_export: Callable[[], None] | None = None,
                 search_fields: Callable[[Any], str] | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.model = RecordTableModel(columns, self)
        self.proxy = FilterProxy(self)
        self.proxy.setSourceModel(self.model)
        if search_fields:
            self.proxy.search_fields = search_fields
        self.empty_text = empty_text
        self.count_noun = "accounts"

        self.search = SearchField("Search username…")
        self.search.textChanged.connect(self._on_search)
        self.filter = QComboBox()
        self._filters = list(filters)
        for name, _ in self._filters:
            self.filter.addItem(name)
        self.filter.setVisible(bool(self._filters))
        self.filter.currentIndexChanged.connect(self._on_filter)
        self.count = QLabel()
        self.count.setObjectName("muted")

        top = QHBoxLayout()
        top.addWidget(self.search, 2)
        top.addWidget(self.filter, 1)
        top.addStretch(0)
        top.addWidget(self.count)
        if on_export:
            btn = QPushButton("Export CSV")
            btn.setIcon(icon("download", T.text_2))
            btn.setToolTip("Export the rows currently shown (search and filter applied)")
            btn.clicked.connect(on_export)
            top.addWidget(btn)
        self.menu_provider: Callable[[list[Any]], list[MenuItem]] | None = None

        self.table = QTableView()
        self.table.setModel(self.proxy)
        self.search.escape_target = self.table
        # Start unsorted so service ordering (e.g. queue priority) is preserved; clicking a
        # header sorts.
        self.table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(False)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setMouseTracking(True)
        self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.verticalHeader().setDefaultSectionSize(T.row_height)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setMinimumSectionSize(60)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._context_menu)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.selectionModel().selectionChanged.connect(
            lambda *_: self.selection_changed.emit())
        self.table.doubleClicked.connect(
            lambda idx: self.activated.emit(self.model.row_at(self.proxy.mapToSource(idx).row())))
        for i, c in enumerate(columns):
            if c.width:
                self.table.setColumnWidth(i, c.width)

        self.empty = EmptyState(empty_title, empty_text)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(top)
        lay.addWidget(self.table, 1)
        lay.addWidget(self.empty, 1)
        if self._filters:
            self.proxy.predicate = self._filters[0][1]
        self._update_count()

    def set_rows(self, rows: Sequence[Any], keep_selection: bool = True) -> None:
        selected = {getattr(r, "id", None) for r in self.selected_rows()} if keep_selection \
            else set()
        self.model.set_rows(rows)
        self._update_count()
        if selected - {None}:
            self.select_ids(selected)

    def select_ids(self, ids: set[Any]) -> None:
        sel = self.table.selectionModel()
        for r in range(self.proxy.rowCount()):
            src = self.proxy.mapToSource(self.proxy.index(r, 0))
            if getattr(self.model.row_at(src.row()), "id", None) in ids:
                self.table.selectRow(r)
                sel.setCurrentIndex(self.proxy.index(r, 0),
                                    sel.SelectionFlag.NoUpdate)
                break

    def select_first(self) -> None:
        if self.proxy.rowCount():
            self.table.selectRow(0)

    def selected_rows(self) -> list[Any]:
        rows = {self.proxy.mapToSource(i).row()
                for i in self.table.selectionModel().selectedRows()}
        return [self.model.row_at(r) for r in sorted(rows)]

    def visible_rows(self) -> list[Any]:
        return [self.model.row_at(self.proxy.mapToSource(self.proxy.index(r, 0)).row())
                for r in range(self.proxy.rowCount())]

    def _on_search(self, text: str) -> None:
        self.proxy.update_filter(text=text.strip().lower().lstrip("@"))
        self._update_count()

    def _on_filter(self, i: int) -> None:
        self.proxy.update_filter(
            predicate=self._filters[i][1] if 0 <= i < len(self._filters) else None)
        self._update_count()

    def _context_menu(self, pos: QPoint) -> None:
        if self.menu_provider is None:
            return
        idx = self.table.indexAt(pos)
        sel = self.table.selectionModel()
        if idx.isValid() and not sel.isRowSelected(idx.row(), QModelIndex()):
            self.table.selectRow(idx.row())
        rows = self.selected_rows()
        if not rows:
            return
        menu = QMenu(self)
        for item in self.menu_provider(rows):
            if item is None:
                menu.addSeparator()
                continue
            text, icon_name, fn, enabled = item
            act = QAction(icon(icon_name, T.text_2) if icon_name else QIcon(), text, menu)
            act.setEnabled(enabled)
            act.triggered.connect(lambda _=False, f=fn: f())
            menu.addAction(act)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def _update_count(self) -> None:
        shown, total = self.proxy.rowCount(), self.model.rowCount()
        noun = self.count_noun
        self.count.setText(f"{shown:,} of {total:,}" if shown != total else f"{total:,} {noun}")
        has_data = total > 0
        self.table.setVisible(has_data)
        self.empty.setVisible(not has_data)


MenuItem = tuple[str, str | None, Callable[[], None], bool] | None


class SearchField(QLineEdit):
    """Search input with a leading icon. Pages focus it with Ctrl+F."""

    def __init__(self, placeholder: str = "Search…", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setPlaceholderText(placeholder)
        self.setClearButtonEnabled(True)
        self.addAction(icon("search", T.muted, 14), QLineEdit.ActionPosition.LeadingPosition)
        self.setObjectName("search")
        self.setToolTip("Search (Ctrl+F) · Esc clears")
        #: Where focus goes on Esc when the field is already empty (usually the table).
        self.escape_target: QWidget | None = None

    def keyPressEvent(self, event) -> None:  # type: ignore[no-untyped-def]
        if event.key() == Qt.Key.Key_Escape:
            if self.text():
                self.clear()
            elif self.escape_target is not None:
                self.escape_target.setFocus()
            event.accept()
            return
        super().keyPressEvent(event)


class EmptyState(QFrame):
    """Purposeful empty state: what's missing and what to do about it."""

    def __init__(self, title: str, body: str = "", *, icon_name: str = "inbox",
                 action: tuple[str, Callable[[], None]] | None = None,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("emptyState")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(T.s6, T.s6, T.s6, T.s6)
        lay.setSpacing(T.s2)
        lay.addStretch(1)
        ic = QLabel()
        ic.setPixmap(icon(icon_name, T.muted, 28).pixmap(28, 28))
        ic.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(ic)
        self.title = QLabel(title)
        self.title.setObjectName("emptyTitle")
        self.title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.title)
        self.body = QLabel(body)
        self.body.setObjectName("emptyBody")
        self.body.setWordWrap(True)
        self.body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.setMaximumWidth(520)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.body)
        row.addStretch(1)
        lay.addLayout(row)
        self.button: QPushButton | None = None
        if action:
            self.button = QPushButton(action[0])
            self.button.setObjectName("primary")
            self.button.clicked.connect(action[1])
            b = QHBoxLayout()
            b.addStretch(1)
            b.addWidget(self.button)
            b.addStretch(1)
            lay.addSpacing(T.s2)
            lay.addLayout(b)
        lay.addStretch(1)

    def set_text(self, title: str, body: str = "") -> None:
        self.title.setText(title)
        self.body.setText(body)

    def text(self) -> str:  # compatibility with QLabel-based checks
        return f"{self.title.text()} {self.body.text()}"


class Metric(QFrame):
    """One figure in a MetricStrip: value, label and an optional hint."""

    def __init__(self, label_text: str, tip: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("metric")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(T.s4, T.s3, T.s4, T.s3)
        lay.setSpacing(2)
        self.value = QLabel("—")
        self.value.setObjectName("metricValue")
        self.label = QLabel(label_text)
        self.label.setObjectName("metricLabel")
        self.hint = QLabel("")
        self.hint.setObjectName("metricHint")
        for w in (self.value, self.label, self.hint):
            lay.addWidget(w)
        if tip:
            self.setToolTip(tip)

    def set(self, value: object, hint: str = "") -> None:
        self.value.setText(f"{value:,}" if isinstance(value, int) else str(value))
        self.hint.setText(hint)


class MetricStrip(QFrame):
    """A single panel of metrics separated by hairlines (not a wall of cards)."""

    def __init__(self, metrics: Sequence[Metric], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("metricStrip")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        for i, m in enumerate(metrics):
            if i:
                line = QFrame()
                line.setObjectName("divider")
                line.setFixedWidth(1)
                line.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
                lay.addWidget(line)
            lay.addWidget(m, 1)


class Toast(QFrame):
    """Non-intrusive notification in the bottom-right corner, optionally with an action."""

    def __init__(self, host: QWidget) -> None:
        super().__init__(host)
        self.setObjectName("toast")
        self.host = host
        lay = QHBoxLayout(self)
        lay.setContentsMargins(T.s3, T.s2, T.s2, T.s2)
        lay.setSpacing(T.s2)
        self.icon = QLabel()
        self.text = QLabel()
        self.text.setObjectName("toastText")
        self.text.setWordWrap(True)
        self.text.setMaximumWidth(380)
        self.action = QPushButton()
        self.action.setObjectName("link")
        self.close_btn = QPushButton()
        self.close_btn.setObjectName("ghost")
        self.close_btn.setIcon(icon("x", T.text_2, 14))
        self.close_btn.setFixedSize(24, 24)
        self.close_btn.setToolTip("Dismiss")
        self.close_btn.clicked.connect(self.hide)
        for w in (self.icon, self.text, self.action, self.close_btn):
            lay.addWidget(w)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.hide)
        self._fn: Callable[[], None] | None = None
        self.action.clicked.connect(self._run_action)
        self.hide()

    def show_message(self, text: str, tone: str = "positive",
                     action: tuple[str, Callable[[], None]] | None = None,
                     timeout_ms: int = 4500) -> None:
        names = {"positive": "circle-check", "warning": "triangle-alert",
                 "danger": "triangle-alert", "info": "info"}

        self.icon.setPixmap(icon(names.get(tone, "info"), TONES.get(tone, T.info), 16)
                            .pixmap(16, 16))
        self.text.setText(text)
        self._fn = action[1] if action else None
        self.action.setVisible(action is not None)
        if action:
            self.action.setText(action[0])
        self.adjustSize()
        self.reposition()
        self.show()
        self.raise_()
        self.timer.start(timeout_ms + (3500 if action else 0))

    def _run_action(self) -> None:
        fn, self._fn = self._fn, None
        self.hide()
        if fn:
            fn()

    def reposition(self) -> None:
        self.adjustSize()
        m = T.s5
        self.move(self.host.width() - self.width() - m, self.host.height() - self.height() - m)


def kbd(text: str) -> QLabel:
    """A keycap label, e.g. kbd("Ctrl+Enter")."""
    k = QLabel(text)
    k.setObjectName("kbd")
    return k


def page_header(title: str, subtitle: str = "", actions: Sequence[QWidget] = ()) -> QWidget:
    w = QWidget()
    outer = QHBoxLayout(w)
    outer.setContentsMargins(0, 0, 0, T.s3)
    outer.setSpacing(T.s4)
    text = QVBoxLayout()
    text.setSpacing(T.s1)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    text.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("pageSubtitle")
        s.setWordWrap(True)
        text.addWidget(s)
    outer.addLayout(text, 1)
    for a in actions:
        outer.addWidget(a, 0, Qt.AlignmentFlag.AlignTop)
    return w


def install_search_shortcut(page: QWidget, field: QLineEdit) -> None:
    QShortcut(QKeySequence.StandardKey.Find, page, activated=lambda: (field.setFocus(),
                                                                      field.selectAll()))
