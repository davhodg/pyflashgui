# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Telling a screen reader what happened when nobody pressed anything.

A screen reader says what the focus is on. A target that stopped answering, an
erase ending four minutes after it was started: all of it was on screen and
none of it was said.

What is said is what somebody would look up for: problems, things right again,
and the end of something they started. Not every line of the Event Log, which
would talk over them. What comes close together is said together and only so
much of it, since twenty failures in a second are one piece of news.
"""

from __future__ import annotations

import re

from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtGui import QAccessible, QAccessibleAnnouncementEvent
from PySide6.QtWidgets import (
    QApplication,
    QListWidgetItem,
    QMessageBox,
    QTableWidgetItem,
    QWidget,
)

from pyflashgui import APP_NAME

#: How long to wait for more, so a burst is one announcement.
GATHER_MS = 400
#: Of one burst, how many are said; the rest are counted.
AT_MOST = 3
#: And how much of each: a traceback or a block of bytes is for reading.
LONGEST = 200
#: The name of the program as a voice can say it: run together it comes out as
#: one word nobody would know.
SPOKEN_NAME = "Py Flash GUI"
#: The name on its own, and not as part of a path, an address or a file's name.
_NAME = re.compile(rf"(?<![\w./\\-]){re.escape(APP_NAME)}(?![\w/\\-]|\.\w)")
#: How long after the focus moves something else is said, a message box's text
#: among it. Any sooner, and what now has the focus is said instead of it.
AFTER_FOCUS_MS = 500


#: A number in hexadecimal: with 0x in front, or the eight digits of an address.
_HEX = re.compile(r"\b0[xX]([0-9A-Fa-f]{2,})\b|\b([0-9A-F]{8})\b")


def _digits(found: re.Match) -> str:
    marked, bare = found.groups()
    return f"hex {' '.join(marked)}" if marked else " ".join(bare)


def spoken(text: str) -> str:
    """``text`` as a voice is to say it: the name of the program in words, and
    an address digit by digit, where 10000000 was said as ten million."""
    return _HEX.sub(_digits, _NAME.sub(SPOKEN_NAME, text))


def name_cell(item: QTableWidgetItem | QListWidgetItem) -> None:
    """Have a cell with an address in it read digit by digit."""
    item.setData(Qt.AccessibleTextRole, spoken(item.text()))


def set_title(window: QWidget, title: str) -> None:
    """Title a window whose title has the program's name in it."""
    window.setWindowTitle(title)
    window.setAccessibleName(spoken(title))


def first_line(text: str) -> str:
    line = next((part.strip() for part in text.splitlines() if part.strip()), "")
    return line if len(line) <= LONGEST else line[:LONGEST].rstrip() + "..."


def say_now(source: QWidget, text: str, urgent: bool = True) -> None:
    """Have it said at once and whole, if anything that reads the screen is running."""
    if text and QAccessible.isActive():
        event = QAccessibleAnnouncementEvent(source, spoken(text))
        event.setPoliteness(
            QAccessible.AnnouncementPoliteness.Assertive
            if urgent
            else QAccessible.AnnouncementPoliteness.Polite
        )
        QAccessible.updateAccessibility(event)


def say_after_focus(source: QWidget, text: str) -> None:
    """Have it said shortly after the focus has moved.

    Urgent, as Narrator drops what is not while it says what now has the
    focus. That is cut off, so ``text`` is to name it again if it matters.
    """
    QTimer.singleShot(AFTER_FOCUS_MS, source, lambda: say_now(source, text))


def say_tick(source: QWidget, on: bool) -> None:
    """Have a tick in a list said as it is changed.

    Qt tells a screen reader of it, but as a change to a cell and not to a
    tick box, and Narrator then says only the key that was pressed.
    """
    say_now(source, "Checked" if on else "Not checked")


class _BoxReader(QTimer):
    """Says what a message box says, once, when there is something to hear it.

    Keeps looking while the box is open, since at start-up a screen reader may
    not have found pyflashgui yet.
    """

    def __init__(self, box: QMessageBox) -> None:
        super().__init__(box, interval=AFTER_FOCUS_MS)
        self.timeout.connect(self._look)
        box.finished.connect(self.stop)
        self.start()

    def _look(self) -> None:
        box = self.parent()  # not kept: this would then keep the box for good
        if box.isVisible() and QAccessible.isActive():
            self.stop()
            # Not urgent: that would cut off the title and the button.
            say_now(box, box.informativeText(), urgent=False)


def read_out(box: QMessageBox) -> None:
    """Have the text under a message box's headline said once the box is open.

    A screen reader says the box's title and the button with the focus, and
    the text between them is neither.
    """
    _BoxReader(box)


class Announcer(QObject):
    def __init__(self, window: QWidget) -> None:
        super().__init__(window)
        self._window = window
        self._waiting: list[str] = []
        self._urgent = False
        self._gather = QTimer(self, singleShot=True, interval=GATHER_MS, timeout=self._send)

    def say(self, text: str, urgent: bool = False) -> None:
        """Have it said, shortly. ``urgent`` breaks into what is being said."""
        if not self.is_heard():
            return
        line = first_line(text)
        if line and line not in self._waiting:
            self._waiting.append(line)
            self._urgent |= urgent
        if self._waiting and not self._gather.isActive():
            self._gather.start()

    @staticmethod
    def is_heard() -> bool:
        """Whether anything that reads the screen is running."""
        return QAccessible.isActive()

    def _send(self) -> None:
        said, more = self._waiting[:AT_MOST], len(self._waiting) - AT_MOST
        urgent, self._waiting, self._urgent = self._urgent, [], False
        if more > 0:
            said.append(f"And {more} more.")
        self._announce("\n".join(said), urgent)

    def _announce(self, text: str, urgent: bool) -> None:
        # From the window in use: a screen reader may not listen to one behind it.
        say_now(QApplication.activeWindow() or self._window, text, urgent)
