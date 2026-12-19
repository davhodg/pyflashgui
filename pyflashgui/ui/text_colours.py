# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""The colours text is written in, where it is not the theme's own.

The Event Log's three, each in two shades: one that reads on a light background
and one that reads on a dark one. The shade is taken from the widget's own
background, and text already on screen changes its shade when the theme is
changed.

What a colour says is always said in words or by the weight of the text as
well: see ACCESSIBILITY.md.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject
from PySide6.QtGui import QColor, QPalette, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import QApplication, QLabel, QPlainTextEdit

from pyflashgui.ui import event_colours

LIGHT, DARK = event_colours.LIGHT, event_colours.DARK


def colour(kind: str, palette: QPalette | None = None) -> QColor:
    """The shade for text on this palette, or on the application's."""
    palette = QApplication.palette() if palette is None else palette
    return QColor((DARK if event_colours.dark_behind(palette) else LIGHT)[kind])


class _LabelFollower(QObject):
    """Keeps one label's text in the shade for the theme.

    Through the palette, not a style sheet: a label with a sheet of its own is
    told nothing when the theme changes, and goes on answering with the old one.
    """

    def __init__(self, label: QLabel) -> None:
        super().__init__(label)
        self.kind = ""
        label.installEventFilter(self)

    def eventFilter(self, label: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.PaletteChange and self.kind:
            self.apply(label)
        return False

    def apply(self, label: QLabel) -> None:
        if not self.kind:
            label.setPalette(QPalette())  # the theme's own again
            return
        shade = colour(self.kind, label.palette())
        if label.palette().color(QPalette.WindowText) != shade:  # setting it is itself a change
            only = QPalette()
            only.setColor(QPalette.WindowText, shade)
            label.setPalette(only)


def write(label: QLabel, kind: str = "", bold: bool = False, italic: bool = False) -> None:
    """Write a label in a colour, or in the theme's own with none."""
    follower = label.findChild(_LabelFollower)
    if follower is None:
        follower = _LabelFollower(label)
    follower.kind = kind
    follower.apply(label)
    font = label.font()
    if (font.bold(), font.italic()) != (bold, italic):
        font.setBold(bold)
        font.setItalic(italic)
        label.setFont(font)


def _swap(palette: QPalette) -> dict[int, QColor]:
    """The shade for this palette, by the one the other theme has."""
    old, new = (LIGHT, DARK) if event_colours.dark_behind(palette) else (DARK, LIGHT)
    return {QColor(old[kind]).rgb(): QColor(new[kind]) for kind in old}


class _LinesFollower(QObject):
    """Puts the coloured lines of a log in the other shade when the theme changes."""

    def eventFilter(self, log: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.PaletteChange:
            swap = _swap(log.palette())
            cursor = QTextCursor(log.document())  # its own, so what is selected stays so
            cursor.beginEditBlock()
            block = log.document().begin()
            while block.isValid():
                pieces = block.begin()
                if not pieces.atEnd():
                    shape = pieces.fragment().charFormat()
                    was = shape.foreground().color().rgb()
                    if shape.hasProperty(QTextFormat.ForegroundBrush) and was in swap:
                        cursor.setPosition(block.position())
                        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
                        only = QTextCharFormat()
                        only.setForeground(swap[was])
                        cursor.mergeCharFormat(only)
                block = block.next()
            cursor.endEditBlock()
        return False


def follow_lines(log: QPlainTextEdit) -> None:
    """Have the lines of a log, each of one colour, follow the theme."""
    log.installEventFilter(_LinesFollower(log))
