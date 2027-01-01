# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Tooltips from the keyboard, what a screen reader is told, and the line
round whatever has the focus."""

import pytest
from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QAccessible, QShortcut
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

from pyflashgui.ui import announce, explain, files_view, focus_ring, keep_focus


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


def test_a_control_is_described_by_the_first_sentence_of_its_tooltip(app):
    assert explain.brief("Find the one\nbefore. Shift+F3.") == "Find the one before."
    assert explain.brief("No stop\n\nAnd more") == "No stop"
    assert explain.brief("") == ""
    button = QPushButton("Do")
    button.setToolTip("Does it. At length.")
    explain.describe(button)
    assert button.accessibleDescription() == "Does it."
    button.setToolTip("Does another. At length.")
    explain.describe(button)
    assert button.accessibleDescription() == "Does another."
    button.setToolTip("")
    explain.describe(button)
    assert button.accessibleDescription() == ""


def test_the_button_pressed_keeps_the_focus_while_what_it_started_is_done(window):
    """Reported with Narrator: connecting went to the Files pane, which was read
    out in place of saying it was connected, and Disconnect had to be found."""
    window.resize(2400, 900)  # the tests' font is wide: room for the button
    window.activateWindow()
    QApplication.processEvents()
    button = window.probe_bar.button
    button.setFocus(Qt.TabFocusReason)
    window.setAttribute(Qt.WA_KeyboardFocusChange)
    moved = []
    QApplication.instance().focusChanged.connect(lambda _old, now: moved.append(now))
    QTest.keyClick(button, Qt.Key_Space)
    assert window.flasher.busy and keep_focus.is_held(button)
    QTest.keyClick(button, Qt.Key_Space)  # does nothing, and does not disconnect
    button.click()  # as a screen reader presses it
    idle(window)
    assert window.flasher.connected and button.isChecked() and button.text() == "Disconnect"
    assert button.hasFocus() and not moved and not keep_focus.is_held(button)


def test_a_button_held_is_greyed_once_the_focus_leaves_it(app):
    window = QWidget()
    row = QVBoxLayout(window)
    button, other = QPushButton("Do"), QLineEdit()
    row.addWidget(button)
    row.addWidget(other)
    window.show()
    window.activateWindow()
    app.processEvents()
    button.setFocus()
    keep_focus.set_enabled(button, False, for_now=True)
    assert not button.isEnabled(), "with the mouse it is greyed at once"
    button.setEnabled(True)
    button.setFocus()
    window.setAttribute(Qt.WA_KeyboardFocusChange)
    keep_focus.set_enabled(button, False, for_now=True)
    assert button.isEnabled() and keep_focus.is_held(button)
    QTest.keyClick(button, Qt.Key_Tab)
    assert other.hasFocus() and not button.isEnabled() and not keep_focus.is_held(button)
    window.deleteLater()


def test_the_target_has_a_name_where_the_focus_is(window):
    line = window.probe_bar.target.lineEdit()
    assert QAccessible.queryAccessibleInterface(line).text(QAccessible.Text.Name) == "Target"


def test_a_screen_reader_is_given_the_row_and_not_every_row_of_a_dump(window, monkeypatch):
    """Asked for the headers of its rows, a table of a million stopped the window."""
    window._show_memory(0x1000, bytes(range(65, 91)) * 4, "sim_single")
    table = window.memory_view.table
    table.setCurrentIndex(table.model().index(1, 0))
    offered = QAccessible.queryAccessibleInterface(table)
    assert offered.role() == QAccessible.Role.List and offered.childCount() == 1
    assert offered.text(QAccessible.Text.Name) == f"The bytes of {window.memory_view.title()}"
    row = offered.child(0)
    assert row.role() == QAccessible.Role.ListItem
    said = row.text(QAccessible.Text.Name)
    assert said.startswith("Address 0 0 0 0 1 0 1 0, Bytes 51 52 53") and ", Text " in said


def test_moving_to_a_row_gives_it_the_focus_and_says_nothing_over_it(window, monkeypatch):
    """Announced, the rows gone through were all read out, one after another."""
    window._show_memory(0x1000, bytes(range(65, 91)) * 4, "sim_single")
    table = window.memory_view.table
    table.setCurrentIndex(table.model().index(1, 0))
    said = []
    monkeypatch.setattr(announce, "say_now", lambda _from, text, urgent=True: said.append(text))
    monkeypatch.setattr(QAccessible, "isActive", staticmethod(lambda: True))
    window.show()
    window.activateWindow()
    QApplication.processEvents()
    table.setFocus()
    before = table.current_row()
    for _ in range(3):
        QTest.keyClick(table, Qt.Key_Down)
    assert table.current_row() is before, "not while the key is held down"
    QTest.qWait(200)
    after = table.current_row()
    assert after is not before, "another thing, for what was being read to be dropped"
    row = QAccessible.queryAccessibleInterface(after)
    assert row.text(QAccessible.Text.Name).startswith("Address 0 0 0 0 1 0 4 0")
    assert row.state().focused and row.rect().height() > 0
    assert not said


def test_an_announcement_is_taken_by_qt(app):
    window = QWidget()
    for urgent in (False, True):
        announce.say_now(window, "said", urgent)


def test_problems_good_news_and_the_end_of_a_job_are_said_and_chatter_is_not(window, monkeypatch):
    said = []
    monkeypatch.setattr(
        window.announcer, "say", lambda text, urgent=False: said.append((text, urgent))
    )
    window.events.information("chatter")
    assert not said
    window.events.warning("odd")
    window.events.error("broken")
    window.events.good("right again")
    window.events.done("Added a file")
    assert said == [
        ("Warning: odd", False),
        ("Error: broken", True),
        ("right again", False),
        ("Added a file", False),
    ]


def test_what_find_and_go_to_come_to_is_said(window, monkeypatch):
    window._show_memory(0x1000, bytes(64), "")
    said, view = [], window.memory_view
    monkeypatch.setattr(announce, "say_now", lambda _from, text, urgent=True: said.append(text))
    view.find.setText("FF")
    view.find_next()
    view.goto.setText("1010")
    view.go_to()
    assert said == ["Not found in what was read.", "At 0x00001010."]


def test_a_workspace_deleted_is_said_past_the_list_filled_again(app, monkeypatch):
    from PySide6.QtWidgets import QMessageBox

    from pyflashgui.core import workspaces
    from pyflashgui.ui import messages
    from pyflashgui.ui.workspace_menu import ManageWorkspaces

    workspaces.create("spare")
    dialog, said = ManageWorkspaces(None, current=workspaces.DEFAULT), []
    monkeypatch.setattr(announce, "say_after_focus", lambda _from, text: said.append(text))
    monkeypatch.setattr(messages, "warning", lambda *_a, **_k: QMessageBox.Yes)
    names = [dialog.list.item(i).data(Qt.UserRole) for i in range(dialog.list.count())]
    dialog.list.setCurrentRow(names.index("spare"))
    dialog._delete()
    assert said == ["spare deleted."]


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


# --- the name of the program -----------------------------------------------------------------
@pytest.mark.parametrize(
    ("text", "said"),
    [
        ("pyflashgui 0.3.0 - bench", "Py Flash GUI 0.3.0 - bench"),
        ("About pyflashgui.", "About Py Flash GUI."),
        ("C:/Git/pyflashgui/a.py", "C:/Git/pyflashgui/a.py"),
        ("pyflashgui.cmd", "pyflashgui.cmd"),
        ("At 0x10000000.", "At hex 1 0 0 0 0 0 0 0."),
        ("10000000, 16 bytes, 0xFF", "1 0 0 0 0 0 0 0, 16 bytes, hex F F"),
        ("1,048,576 bytes in 12345 ms", "1,048,576 bytes in 12345 ms"),
    ],
)
def test_the_name_is_said_as_words_and_a_path_is_left_alone(text, said):
    assert announce.spoken(text) == said


def test_an_address_in_a_list_is_read_digit_by_digit_and_shown_as_it_was(window, tmp_path):
    from test_flash_panes import FLASH_AT, hex_file

    files = window.files_view
    files.add_files([hex_file(tmp_path, "a.hex", FLASH_AT, bytes(16))])
    for table, column in ((files.table, files_view.ADDRESS), (files.map_view.pieces, 1)):
        assert table.item(0, column).text() == "08000000"
        index = table.model().index(0, column)
        assert index.data(Qt.AccessibleTextRole) == "0 8 0 0 0 0 0 0"


def test_the_window_shows_the_name_and_is_called_it_in_words(window):
    assert window.windowTitle().startswith("pyflashgui ")
    name = QAccessible.queryAccessibleInterface(window).text(QAccessible.Name)
    assert name.startswith("Py Flash GUI ")
