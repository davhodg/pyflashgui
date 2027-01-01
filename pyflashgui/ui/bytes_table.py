# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""A table of a million rows that a screen reader can be given.

Qt offers a screen reader every cell of a table, and answers what it asks by
making something for each row: two seconds for a megabyte, most of a minute
for sixteen, with the window stopped meanwhile. This one is offered as a list
of one thing, the row the keyboard is on, which is given the focus again each
time it changes.
"""

from __future__ import annotations

from PySide6.QtCore import QItemSelection, QModelIndex, QRect, Qt, QTimer
from PySide6.QtGui import QAccessible, QAccessibleEvent, QAccessibleInterface
from PySide6.QtWidgets import QAbstractItemView, QAccessibleWidget, QTableView, QWidget
from shiboken6 import isValid

from pyflashgui.ui import announce

RESTED_MS = 50


class _Row(QWidget):
    """Stands for the current row to a screen reader, and is never shown."""

    def __init__(self, table: BytesTable) -> None:
        super().__init__(table)
        self.table = table
        self.hide()


class BytesTable(QTableView):
    def __init__(self) -> None:
        super().__init__()
        #: What a screen reader is told has the focus: the current row, as one
        #: of these and then the other. Moving from one to the other is what
        #: has it drop the row it was reading, as it does in any other list,
        #: where an announcement would wait for its turn.
        self._rows = (_Row(self), _Row(self))
        #: With a key held down, only the row it stops on is told of.
        self._settled = QTimer(self, singleShot=True, interval=RESTED_MS)
        self._settled.timeout.connect(self._tell_row)
        _offer()

    def current_row(self) -> _Row:
        return self._rows[0]

    def _tell_row(self) -> None:
        if self.hasFocus() and QAccessible.isActive():
            self._rows = self._rows[::-1]
            event = QAccessibleEvent(self._rows[0], QAccessible.Event.Focus)
            QAccessible.updateAccessibility(event)

    def row_text(self) -> str:
        """The row the keyboard is on, in words. Empty when it is on none."""
        at, model = self.currentIndex(), self.model()
        if model is None or not at.isValid():
            return ""
        cells = (
            (
                model.headerData(column, Qt.Horizontal),
                str(model.index(at.row(), column).data() or "").strip(),
            )
            for column in range(model.columnCount())
            if not self.isColumnHidden(column)
        )
        return ", ".join(f"{heading} {cell}" for heading, cell in cells if cell)

    # Past QTableView's own, which tell a screen reader of a cell it is not offered.
    def currentChanged(self, current: QModelIndex, previous: QModelIndex) -> None:
        QAbstractItemView.currentChanged(self, current, previous)
        if self.hasFocus() and current.row() != previous.row() and QAccessible.isActive():
            self._settled.start()

    def selectionChanged(self, selected: QItemSelection, deselected: QItemSelection) -> None:
        QAbstractItemView.selectionChanged(self, selected, deselected)


class _Offered(QAccessibleWidget):
    """The table: a list with one thing in it, the current row."""

    def __init__(self, table: BytesTable) -> None:
        super().__init__(table, QAccessible.Role.List)
        self._table = table

    def _row(self) -> QAccessibleInterface | None:
        if not isValid(self._table) or not self._table.row_text():
            return None
        return QAccessible.queryAccessibleInterface(self._table.current_row())

    def childCount(self) -> int:
        return 1 if isValid(self._table) and self._table.row_text() else 0

    def child(self, index: int) -> QAccessibleInterface | None:
        return self._row() if index == 0 else None

    def indexOfChild(self, _child: QAccessibleInterface) -> int:
        return 0 if self.childCount() else -1

    def focusChild(self) -> QAccessibleInterface | None:
        return self._row() if isValid(self._table) and self._table.hasFocus() else None


class _OfferedRow(QAccessibleWidget):
    def __init__(self, row: _Row) -> None:
        super().__init__(row, QAccessible.Role.ListItem)
        self._row = row

    def text(self, which: QAccessible.Text) -> str:
        if which == QAccessible.Text.Name and isValid(self._row):
            return announce.spoken(self._row.table.row_text())
        return ""

    def rect(self) -> QRect:
        if not isValid(self._row):
            return QRect()
        table = self._row.table
        area = table.visualRect(table.currentIndex())
        area.setLeft(0)
        area.setWidth(table.viewport().width())
        return QRect(table.viewport().mapToGlobal(area.topLeft()), area.size())

    def state(self) -> QAccessible.State:
        state = super().state()
        if isValid(self._row):
            on = self._row.table.hasFocus()
            state.invisible = state.offscreen = False
            state.focusable = state.selectable = state.selected = True
            state.focused = on
        return state


def _factory(_kind: str, thing: object) -> QAccessibleInterface | None:
    if isinstance(thing, BytesTable):
        return _Offered(thing)
    return _OfferedRow(thing) if isinstance(thing, _Row) else None


_offered = False


def _offer() -> None:
    global _offered
    if not _offered:
        _offered = True
        QAccessible.installFactory(_factory)
