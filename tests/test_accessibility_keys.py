# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Tooltips from the keyboard, what a screen reader is told, and the line
round whatever has the focus."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QTabBar,
    QTableWidget,
    QTableWidgetItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)
from test_flash_panes import connect, idle
from test_flash_panes import window as window

from pyflashgui.ui import announce, explain, focus_ring


@pytest.fixture(autouse=True)
def clean():
    yield
    QToolTip.hideText()


# --- tooltips --------------------------------------------------------------------------------
def test_what_is_explained_is_the_part_picked_out_then_the_control_then_what_holds_it(app):
    outer = QWidget()
    outer.setToolTip("outer")
    box = QLineEdit(outer)
    assert explain.explanation(box)[0] == "outer"
    box.setToolTip("box")
    assert explain.explanation(box)[0] == "box"

    table = QTableWidget(1, 2, outer)
    table.setToolTip("table")
    cell = QTableWidgetItem("x")
    cell.setToolTip("cell")
    table.setItem(0, 0, cell)
    table.setCurrentCell(0, 0)
    assert explain.explanation(table)[0] == "cell"
    table.setCurrentCell(0, 1)
    assert explain.explanation(table)[0] == "table"

    choice = QComboBox(outer)
    choice.setToolTip("drop-down")
    choice.addItem("one")
    choice.setItemData(0, "the first", Qt.ToolTipRole)
    said = explain.explanation(choice)[0]
    assert "drop-down" in said and "the first" in said


def test_a_window_is_where_looking_for_an_explanation_stops(app):
    outer = QWidget()
    outer.setToolTip("outer")
    dialog = QDialog(outer)
    button = QPushButton("OK", dialog)
    assert explain.explanation(button)[0] == ""


def test_a_dialog_has_the_keys_once_it_has_the_focus(app):
    explain.follow(app)
    dialog = QDialog()
    box = QLineEdit(dialog)
    box.setToolTip("what it is for")
    dialog.show()
    dialog.activateWindow()
    box.setFocus()
    app.processEvents()
    assert QApplication.focusWidget() is box
    QTest.keyClick(box, Qt.Key_F1, Qt.ControlModifier)
    assert QToolTip.isVisible() and QToolTip.text() == "what it is for"
    kept = len(dialog.findChildren(QShortcut))
    QTest.keyClick(box, Qt.Key_F1, Qt.ControlModifier)
    app.processEvents()
    assert len(dialog.findChildren(QShortcut)) == kept, "one to a window, however often it is used"
    dialog.close()


@pytest.mark.parametrize(
    ("key", "modifier", "opens"),
    [
        (Qt.Key_Down, Qt.AltModifier, True),
        (Qt.Key_Up, Qt.AltModifier, True),
        (Qt.Key_F4, Qt.NoModifier, True),
        (Qt.Key_F4, Qt.AltModifier, False),
        (Qt.Key_Down, Qt.NoModifier, False),
    ],
)
def test_the_keys_open_what_is_under_a_split_buttons_arrow(app, monkeypatch, key, modifier, opens):
    from pyflashgui.ui.buttons import SplitButton

    pressed, shown = [], []
    button = SplitButton("Do", "", lambda: pressed.append(1))
    monkeypatch.setattr(button, "showMenu", lambda: shown.append(1))
    QTest.keyClick(button, key, modifier)
    assert shown == ([1] if opens else []) and not pressed
    QTest.keyClick(button, Qt.Key_Space)
    assert pressed == [1]


def test_an_open_menu_explains_the_entry_picked_out(app):
    menu = QMenu()
    explain.in_menu(menu)
    entry = menu.addAction("Read")
    entry.setToolTip("Reads it.")
    plain = menu.addAction("Plain")
    menu.popup(menu.pos())
    menu.setActiveAction(plain)
    QTest.keyClick(menu, Qt.Key_F1, Qt.ControlModifier)
    assert not QToolTip.isVisible()
    menu.setActiveAction(entry)
    QTest.keyClick(menu, Qt.Key_F1, Qt.ControlModifier)
    assert QToolTip.isVisible() and QToolTip.text() == "Reads it." and menu.isVisible()
    menu.close()


def test_the_greyed_controls_nearest_the_focus_are_explained(app):
    window = QWidget()
    outer = QVBoxLayout(window)
    near, far = QWidget(), QWidget()
    outer.addWidget(near)
    outer.addWidget(far)
    row = QVBoxLayout(near)
    box, waiting, hidden = QLineEdit(), QPushButton("&Send"), QPushButton("Gone")
    for widget in (box, waiting, hidden):
        row.addWidget(widget)
    waiting.setEnabled(False)
    waiting.setToolTip("needs a node")
    hidden.setEnabled(False)
    hidden.setToolTip("never shown")
    hidden.hide()
    other = QPushButton("Far", far)
    other.setEnabled(False)
    other.setToolTip("elsewhere")
    said, _where = explain.greyed(box)
    assert said == f"{explain.GREYED_TITLE}\n\nSend: needs a node"
    assert "never shown" not in said and "elsewhere" not in said
    waiting.setEnabled(True)
    assert "elsewhere" in explain.greyed(box)[0], "then whatever is further off"
    other.setEnabled(True)
    assert explain.greyed(box)[0] == explain.NOTHING_GREYED


# --- said aloud --------------------------------------------------------------------------------
@pytest.fixture
def heard(app, monkeypatch):
    window = QWidget()
    announcer = announce.Announcer(window)
    said = []
    monkeypatch.setattr(announce.Announcer, "is_heard", staticmethod(lambda: True))
    monkeypatch.setattr(announcer, "_announce", lambda text, urgent: said.append((text, urgent)))
    yield announcer, said
    window.deleteLater()


def test_what_comes_close_together_is_said_together_and_not_all_of_it(heard):
    announcer, said = heard
    for i in range(10):
        announcer.say(f"failure {i}", urgent=i == 4)
        announcer.say(f"failure {i}")
    announcer._gather.timeout.emit()
    ((text, urgent),) = said
    assert "failure 0" in text and "failure 9" not in text
    assert text.count("failure 0") == 1 and urgent
    assert str(10 - announce.AT_MOST) in text
    announcer.say("one more")
    announcer._gather.timeout.emit()
    assert said[-1] == ("one more", False), "and the next starts afresh"


def test_only_the_first_line_is_said_and_not_at_any_length():
    assert announce.first_line("\n one \ntwo") == "one"
    assert len(announce.first_line("x" * 10_000)) < 300


def test_nothing_is_gathered_with_no_screen_reader(app, monkeypatch):
    monkeypatch.setattr(announce.Announcer, "is_heard", staticmethod(lambda: False))
    window = QWidget()
    announcer = announce.Announcer(window)
    announcer.say("unheard")
    assert not announcer._waiting and not announcer._gather.isActive()


def test_an_announcement_is_taken_by_qt(app):
    window = QWidget()
    for urgent in (False, True):
        announce.Announcer(window)._announce("said", urgent)


def test_problems_good_news_and_the_end_of_a_job_are_said_and_chatter_is_not(window, monkeypatch):
    said = []
    monkeypatch.setattr(window.announcer, "say", lambda text, urgent=False: said.append(urgent))
    window.events.information("chatter")
    assert not said
    window.events.warning("odd")
    window.events.error("broken")
    window.events.good("right again")
    assert said == [False, True, False]


def test_the_end_of_a_reset_is_said_though_it_is_only_information(window):
    connect(window)
    said = []
    window.events.announced.connect(said.append)
    window.flasher.reset()
    idle(window)
    assert said == ["Reset sim_single."]


# --- where the focus is ---------------------------------------------------------------------------
def test_a_list_a_text_and_a_row_of_tabs_are_ringed_once_the_keyboard_is_used(app):
    focus_ring.follow(app)
    window = QWidget()
    layout = QVBoxLayout(window)
    parts = [QLineEdit(), QTableWidget(0, 1), QPlainTextEdit(), QTabBar()]
    parts[2].setReadOnly(True)
    parts[2].setFocusPolicy(Qt.StrongFocus)
    parts[3].addTab("A")
    for part in parts:
        layout.addWidget(part)
    window.show()
    window.activateWindow()
    app.processEvents()

    def ringed():
        return [
            p for p in parts if any(r.isVisible() for r in p.findChildren(focus_ring.FocusRing))
        ]

    parts[1].setFocus()
    assert not ringed(), "not for a click"
    parts[0].setFocus()
    parts[1].setTabKeyNavigation(False)
    for part in parts[1:]:
        QTest.keyClick(QApplication.focusWidget(), Qt.Key_Tab)
        assert QApplication.focusWidget() is part and ringed() == [part]
    for part in reversed(parts[1:3]):
        QTest.keyClick(QApplication.focusWidget(), Qt.Key_Backtab)
        assert ringed() == [part]
    window.resize(500, 600)
    app.processEvents()
    ring = next(r for r in parts[1].findChildren(focus_ring.FocusRing) if r.isVisible())
    assert ring.geometry() == parts[1].rect()
    parts[0].setFocus()
    assert not ringed(), "an entry box shows it itself"
    QTest.keyClick(parts[0], Qt.Key_Tab)
    assert ringed() == [parts[1]]
    parts[1].deleteLater()
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    parts[0].setFocus()  # with the ring gone along with what it was round
    window.close()
