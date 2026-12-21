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
    QSortFilterProxyModel,
    Qt,
    Signal,
    Slot,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableView,
    QVBoxLayout,
    QWidget,
)

from app.core.enums import label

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
        if role == Qt.ItemDataRole.DisplayRole and orientation == Qt.Orientation.Horizontal:
            return self.columns[section].header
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
            return col.tooltip(row)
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

        self.search = QLineEdit(placeholderText="Search username…")
        self.search.setClearButtonEnabled(True)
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
            btn = QPushButton("Export CSV…")
            btn.clicked.connect(on_export)
            top.addWidget(btn)

        self.table = QTableView()
        self.table.setModel(self.proxy)
        # Start unsorted so service ordering (e.g. queue priority) is preserved; clicking a
        # header sorts.
        self.table.horizontalHeader().setSortIndicator(-1, Qt.SortOrder.AscendingOrder)
        self.table.setSortingEnabled(True)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.selectionModel().selectionChanged.connect(
            lambda *_: self.selection_changed.emit())
        self.table.doubleClicked.connect(
            lambda idx: self.activated.emit(self.model.row_at(self.proxy.mapToSource(idx).row())))
        for i, c in enumerate(columns):
            if c.width:
                self.table.setColumnWidth(i, c.width)

        self.empty = QLabel(empty_text)
        self.empty.setObjectName("emptyState")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setWordWrap(True)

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

    def _update_count(self) -> None:
        shown, total = self.proxy.rowCount(), self.model.rowCount()
        self.count.setText(f"{shown} of {total}" if shown != total else f"{total} accounts")
        has_data = total > 0
        self.table.setVisible(has_data)
        self.empty.setVisible(not has_data)


class StatCard(QFrame):
    def __init__(self, title: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("statCard")
        self.value = QLabel("—")
        self.value.setObjectName("statValue")
        self.title = QLabel(title)
        self.title.setObjectName("statTitle")
        self.hint = QLabel("")
        self.hint.setObjectName("muted")
        lay = QVBoxLayout(self)
        lay.addWidget(self.value)
        lay.addWidget(self.title)
        lay.addWidget(self.hint)

    def set(self, value: object, hint: str = "") -> None:
        self.value.setText(str(value))
        self.hint.setText(hint)


def page_header(title: str, subtitle: str = "") -> QWidget:
    w = QWidget()
    lay = QVBoxLayout(w)
    lay.setContentsMargins(0, 0, 0, 8)
    t = QLabel(title)
    t.setObjectName("pageTitle")
    lay.addWidget(t)
    if subtitle:
        s = QLabel(subtitle)
        s.setObjectName("muted")
        s.setWordWrap(True)
        lay.addWidget(s)
    return w
