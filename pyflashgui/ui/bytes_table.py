# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""A table of a million rows that a screen reader can be given.

Qt offers a screen reader every cell of a table, and answers what it asks by
making something for each row: two seconds for a megabyte, most of a minute
for sixteen, with the window stopped meanwhile. This one is offered as a list
with nothing in it to go through, named after the row it is on, and the row is
said when it changes.
"""

from __future__ import annotations

from PySide6.QtCore import QItemSelection, QModelIndex, Qt, QTimer
from PySide6.QtGui import QAccessible, QAccessibleInterface
from PySide6.QtWidgets import QAbstractItemView, QAccessibleWidget, QTableView
from shiboken6 import isValid

from pyflashgui.ui import announce

RESTED_MS = 150


class BytesTable(QTableView):
    def __init__(self) -> None:
        super().__init__()
        #: A row is said once the keyboard rests on it: held down, a key would
        #: have every row it went through said, one after another.
        self._settled = QTimer(self, singleShot=True, interval=RESTED_MS)
        self._settled.timeout.connect(self._say_row)
        _offer()

    def _say_row(self) -> None:
        if self.hasFocus():
            announce.say_now(self, self.row_text())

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
    def __init__(self, table: BytesTable) -> None:
        super().__init__(table, QAccessible.Role.List)
        self._table = table

    def childCount(self) -> int:
        return 0

    def child(self, _index: int) -> QAccessibleInterface | None:
        return None

    def text(self, which: QAccessible.Text) -> str:
        said = super().text(which)
        if which == QAccessible.Text.Name and isValid(self._table):
            said = ". ".join(part for part in (said, self._table.row_text()) if part)
            return announce.spoken(said)
        return said


def _factory(_kind: str, thing: object) -> QAccessibleInterface | None:
    return _Offered(thing) if isinstance(thing, BytesTable) else None


_offered = False


def _offer() -> None:
    global _offered
    if not _offered:
        _offered = True
        QAccessible.installFactory(_factory)
