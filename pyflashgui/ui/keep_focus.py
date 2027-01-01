# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Greying a button while something is done, without taking the keyboard off it.

Qt moves the focus on from a control that is greyed, and does not bring it
back. Pressing Connect left the focus in the Files pane: a screen reader read
that out in place of saying that the target was connected, and Disconnect had
to be looked for. So the button with the focus is only greyed once the focus
leaves it, and until then pressing it does nothing.

Only for somebody working from the keyboard. With the mouse nobody minds where
the focus went, and a button that is not greyed looks as if it can be pressed.
"""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import QWidget

_PRESSES = (
    QEvent.KeyPress,
    QEvent.MouseButtonPress,
    QEvent.MouseButtonDblClick,
)
#: What still goes through: to move on, and to ask what the button is.
_MOVES = (Qt.Key_Tab, Qt.Key_Backtab, Qt.Key_F1)
#: The focus comes back from these by itself.
_FOR_NOW = (Qt.ActiveWindowFocusReason, Qt.PopupFocusReason, Qt.MenuBarFocusReason)


class _Held(QObject):
    """Takes what is pressed on a button that should be greyed."""

    def eventFilter(self, button: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.FocusOut and event.reason() not in _FOR_NOW:
            button.removeEventFilter(self)
            button.setProperty("held", False)
            button.setEnabled(False)
            return False
        return event.type() in _PRESSES and not (
            event.type() == QEvent.KeyPress and event.key() in _MOVES
        )


_held: _Held | None = None


def is_held(button: QWidget) -> bool:
    return bool(button.property("held"))


def set_enabled(button: QWidget, on: bool, for_now: bool) -> None:
    """Enable a button or grey it. ``for_now`` is that it will soon be back."""
    global _held
    if _held is None:
        _held = _Held()
    from_keys = button.window().testAttribute(Qt.WA_KeyboardFocusChange) or QAccessible.isActive()
    hold = not on and for_now and button.hasFocus() and from_keys
    if hold != is_held(button):
        button.setProperty("held", hold)
        if hold:
            button.installEventFilter(_held)
        else:
            button.removeEventFilter(_held)
    if not hold:
        button.setEnabled(on)
