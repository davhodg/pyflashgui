# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""The Python Console, and ``flash``, on the simulated probe."""

import time

import bincopy
import pytest
from PySide6.QtCore import QCoreApplication, QSettings, Qt, QTimer

from pyflashgui import backends
from pyflashgui.ui import probe_bar
from pyflashgui.ui.console_view import ConsoleView
from pyflashgui.ui.scripting import ScriptError, ScriptStoppedError

PROBE = "SIM0001"
FLASH_AT = 0x0800_0000
RAM_AT = 0x2000_0000


def wait_for(condition, timeout: float = 5.0) -> None:
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            raise AssertionError("it did not happen in time")
        QCoreApplication.processEvents()
        time.sleep(0.002)


def hex_file(folder, name: str, address: int, data: bytes) -> str:
    made = bincopy.BinFile()
    made.add_binary(data, address=address)
    path = folder / name
    path.write_text(made.as_ihex())
    return str(path)


@pytest.fixture
def window(app, tmp_path, monkeypatch):
    from pyflashgui.core import workspaces
    from pyflashgui.core.settings import Settings
    from pyflashgui.ui.main_window import MainWindow

    monkeypatch.setenv("PYFLASHGUI_HOME", str(tmp_path / "home"))
    QSettings().clear()
    settings = Settings(workspaces.settings_path())
    settings.set(probe_bar.BACKEND_KEY, "simulated")
    settings.set(probe_bar.TARGET_KEY, "sim_single")
    made = MainWindow()
    made.said = []
    made.events.posted.connect(lambda message, level: made.said.append((level, message)))
    made.show()
    wait_for(lambda: made.probe_bar.chosen_probe() == PROBE and made.flasher.regions)
    yield made
    wait_for(lambda: not made.flasher.busy)
    for entry in made.files_view.entries:
        entry.unsaved = False
    made.close()


@pytest.fixture
def flash(window):
    return window.flash


@pytest.fixture
def console(window) -> ConsoleView:
    view = window.panes.view("console")
    view.output.clear()
    return view


def typed(console: ConsoleView, *lines: str) -> str:
    """What the console shows after these lines are typed into it."""
    console.output.clear()
    for line in lines:
        console.input.setText(line)
        console.input.entered.emit()
    return console.output.toPlainText()


def board():
    return backends.get("simulated").board(PROBE)


# --- flash ----------------------------------------------------------------------------
def test_each_call_waits_for_its_answer(flash, tmp_path):
    assert repr(flash) == "<flash: not connected>"
    flash.connect()
    assert flash.connected and flash.target == "sim_single" and flash.probe == PROBE
    assert repr(flash) == f"<flash: sim_single through probe {PROBE}>"
    flash.connect()  # what is connected already is left as it is

    flash.program(hex_file(tmp_path, "app.hex", FLASH_AT, b"hello"))
    assert flash.read(FLASH_AT, 5) == b"hello"
    assert board().resets == 0, "left stopped, as Program and verify leaves it"
    assert flash.verify(hex_file(tmp_path, "other.hex", FLASH_AT, b"HELLO")) is False
    assert flash.verify(str(tmp_path / "app.hex")) is True

    flash.erase(FLASH_AT, 0x1000)
    assert flash.read(FLASH_AT, 5) == b"\xff" * 5
    flash.program(str(tmp_path / "app.hex"), verify=False, reset=True)
    assert board().resets == 1, "started when asked to be"
    flash.erase()
    assert flash.read(FLASH_AT, 5) == b"\xff" * 5

    flash.write(RAM_AT, b"\x01\x02")
    assert flash.read(RAM_AT, 2) == b"\x01\x02"
    flash.reset(halt=True)
    assert board().resets == 2

    flash.disconnect()
    assert not flash.connected


def test_a_read_by_a_script_is_not_listed_unless_asked(window, flash):
    flash.connect()
    flash.read(FLASH_AT, 16)
    assert window.files_view.entries == []
    flash.read(FLASH_AT, 16, show=True)
    assert [e.name for e in window.files_view.entries] == ["Read 1"]
    assert window.files_view.entries[0].target == "sim_single"


def test_what_is_ticked_is_programmed_when_nothing_is_named(window, flash, tmp_path):
    flash.connect()
    with pytest.raises(ScriptError, match="Nothing is ticked"):
        flash.program()
    window.files_view.add_files([hex_file(tmp_path, "app.hex", FLASH_AT + 0x100, b"ticked")])
    flash.program()
    assert flash.read(FLASH_AT + 0x100, 6) == b"ticked"
    assert flash.verify() is True


def test_what_was_not_done_is_raised_with_the_event_logs_words(flash, tmp_path):
    with pytest.raises(ScriptError, match="needs a probe connected"):
        flash.read(FLASH_AT, 4)
    flash.connect()
    with pytest.raises(
        ScriptError, match=r"Not written: 0x08000000 is flash \(flash\), and flash is programmed"
    ):
        flash.write(FLASH_AT, b"\x00")
    with pytest.raises(ScriptError, match="Not programmed: "):
        flash.program(hex_file(tmp_path, "far.hex", 0x3000_0000, b"nowhere"))
    with pytest.raises(ScriptError, match="cannot be read"):
        flash.program(str(tmp_path / "missing.hex"))
    with pytest.raises(ScriptError, match="give both an address and a length"):
        flash.erase(FLASH_AT)
    with pytest.raises(ScriptError, match="The target has no memory at 0x30000000"):
        flash.read(0x3000_0000, 4)
    with pytest.raises(ScriptError, match="Disconnect first"):
        flash.connect(target="sim_dual")


def test_a_raw_binary_is_given_its_address(flash, tmp_path):
    raw = tmp_path / "app.bin"
    raw.write_bytes(b"raw!")
    flash.connect()
    flash.program(str(raw), address=FLASH_AT + 0x2000)
    assert flash.read(FLASH_AT + 0x2000, 4) == b"raw!"


def test_a_question_answered_no_stops_the_script(window, flash, tmp_path, monkeypatch):
    flash.connect()
    monkeypatch.setattr(window.files_view, "may_erase", lambda _ranges: False)
    with pytest.raises(ScriptError, match="answered No"):
        flash.erase()


# --- the console ----------------------------------------------------------------------
def test_the_console_has_flash_and_shows_what_is_printed(window, console):
    shown = typed(console, "flash.connect()", "print(flash.read(0x08000000, 4).hex())")
    assert "ffffffff" in shown
    assert window.flasher.connected


def test_a_script_error_is_a_sentence_and_a_mistake_is_a_traceback(console):
    shown = typed(console, "flash.read(0, 4)")
    assert "ScriptError: Reading needs a probe connected to a target first." in shown
    assert "Traceback" not in shown
    shown = typed(console, "no_such_name")
    assert "Traceback" in shown and "NameError" in shown


def test_a_block_over_several_lines_is_run_when_it_ends(console):
    console.input.setText("for n in range(2):")
    console.input.entered.emit()
    assert console.prompt.text() == "..."
    shown = typed(console, "    print('line', n)", "")
    assert "line 0" in shown and "line 1" in shown
    assert console.prompt.text() == ">>>"


def test_several_lines_typed_or_pasted_run_together(console):
    """Asked for: there was no way to type a second line, or paste several."""
    shown = typed(console, "a = 2\nfor n in range(2):\n    print('line', n)\na * 3")
    assert "line 0" in shown and "line 1" in shown
    assert shown.rstrip().endswith("6"), "a value is shown, as the prompt shows it"
    assert ">>> a = 2\n... for n in range(2):" in shown
    assert console.prompt.text() == ">>>"


def test_shift_enter_starts_another_line_indented_after_a_colon(console):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent

    console.input.setText("for n in range(2):")
    shift_enter = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.ShiftModifier)
    console.input.keyPressEvent(shift_enter)
    assert console.input.text() == "for n in range(2):\n    "
    console.input.insertPlainText("print(n)")
    enter = QKeyEvent(QEvent.KeyPress, Qt.Key_Return, Qt.NoModifier)
    console.output.clear()
    console.input.keyPressEvent(enter)
    assert "0\n1" in console.output.toPlainText()
    assert console.input.text() == ""


def test_a_mistake_in_several_lines_is_shown_as_python_shows_it(console):
    shown = typed(console, "a = (\nb = 1")
    assert "SyntaxError" in shown


def test_a_script_runs_with_the_same_names_and_prints_as_it_goes(window, console, tmp_path):
    script = tmp_path / "check.py"
    script.write_text(
        "flash.connect()\n"
        "flash.write(0x20000000, b'abc')\n"
        "print('read', flash.read(0x20000000, 3))\n"
        "log('from the script')\n"
        "raise SystemExit(3)\n",
        encoding="utf-8",
    )
    console.run_file(str(script))
    shown = console.output.toPlainText()
    assert f"--- running {script}" in shown
    assert "read b'abc'" in shown
    assert "the script called exit" in shown
    assert f"--- {script} has finished" in shown
    logged = [message for _level, message in window.said]
    assert "from the script" in logged
    began = logged.index(f"Running the script {script}")
    assert began < next(i for i, line in enumerate(logged) if line.startswith("Connecting to"))


def test_stop_ends_a_script_at_its_next_wait(console):
    QTimer.singleShot(100, console.stop)
    started = time.monotonic()
    console.run_source("while True:\n    wait(0.05)\n", "forever.py")
    assert time.monotonic() - started < 3
    assert "Stopped." in console.output.toPlainText()
    assert not console.running and console.input.isEnabled()


def test_a_stopped_flash_call_raises_stopped(flash):
    flash.stop()
    with pytest.raises(ScriptStoppedError):
        flash.wait(0)
    flash.started()
    flash.wait(0)


def test_the_window_does_not_close_while_a_script_runs(window, console, monkeypatch):
    from pyflashgui.ui import messages

    boxes = []
    monkeypatch.setattr(messages, "warning", lambda _parent, title, text: boxes.append(text))
    console.run_source("window.close()\nprint('still open:', window.isVisible())\n")
    assert "still open: True" in console.output.toPlainText()
    assert any("A script is running" in message for _level, message in window.said)
    assert len(boxes) == 1 and "A script is running" in boxes[0]


def test_the_console_is_in_the_view_menu_and_opens_in_front(window):
    entries = {a.text(): a for a in window.view_menu.actions()}
    assert "Python Console" in entries
    dock = window.panes.docks["console"]
    assert dock.isHidden(), "it starts hidden"
    entries["Python Console"].trigger()
    assert not dock.isHidden() and dock.isFloating(), "and the first time, in front"

    window.reset_layout_action.trigger()
    assert dock.isHidden() and not dock.isFloating()
    window._build_view_menu()
    {a.text(): a for a in window.view_menu.actions()}["Python Console"].trigger()
    assert dock.isFloating(), "in front again, as at first"


def test_the_output_can_be_cleared_from_its_right_click(window):
    from pyflashgui.ui import clear_menu

    output = window.console.output
    output.setPlainText(">>> 1 + 1\n2\n")
    assert output.contextMenuPolicy() == Qt.CustomContextMenu, "the menu with Clear all, not Qt's"
    menu = clear_menu.menu(output)
    clear = next(a for a in menu.actions() if a.text() == "Clear all")
    clear.trigger()
    assert output.toPlainText() == ""


def test_there_is_no_clear_button_beside_run_and_stop(window):
    """Rarely wanted, and on the output's right-click as Clear all."""
    from PySide6.QtWidgets import QPushButton

    named = {b.text() for b in window.console.findChildren(QPushButton)}
    assert "Clear" not in named and {"Run script...", "Stop"} <= named


def test_a_line_too_long_for_the_box_is_folded_and_all_of_it_is_shown(window, console):
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QKeyEvent, QTextCursor

    window.panes.show("console")  # folded to the width it has on screen
    QCoreApplication.processEvents()
    box = console.input
    box.setText("1")
    QCoreApplication.processEvents()
    one = box.height()
    typed(console, "41 + 1")
    line = "print(" + ", ".join(f"flash.read(0x{n:08X}, 4)" for n in range(20)) + ")"
    box.setText(line)
    QCoreApplication.processEvents()
    rows = box._rows()
    assert rows > 1 and box.text() == line, "folded on screen only"
    assert box.height() >= one + (min(rows, 10) - 1) * box.fontMetrics().lineSpacing()
    assert rows > 10 or box.verticalScrollBar().value() == 0, "its first row is in sight"
    assert not box.horizontalScrollBar().isVisible()
    assert box.verticalScrollBar().isVisible() == (rows > 10)

    up = QKeyEvent(QEvent.KeyPress, Qt.Key_Up, Qt.NoModifier)
    box.keyPressEvent(up)
    assert box.text() == line, "up a row of the same line, not back to the last one typed"
    box.moveCursor(QTextCursor.Start)
    box.keyPressEvent(up)
    assert box.text() == "41 + 1"
    QCoreApplication.processEvents()
    assert box.height() == one


def test_a_short_pane_is_not_pushed_taller_by_what_is_typed(window):
    """The box scrolls instead, and the pane can be made smaller with it full."""
    console = ConsoleView({}, window.flash, window.ctx)
    console.show()
    least = console.minimumSizeHint().height()
    console.input.setText("\n".join(f"a{n} = {n}" for n in range(30)))
    assert console.minimumSizeHint().height() == least
    box = console.input
    for height in (600, 200, least):
        console.resize(700, height)
        for _ in range(5):
            QCoreApplication.processEvents()
        assert console.height() == height
        assert console.output.isVisible() and console.output.height() > 0
        assert box.height() <= box._height_of(10)
        assert box.verticalScrollBar().isVisible()
        at = box.cursorRect()
        assert 0 <= at.top() and at.bottom() <= box.viewport().height() + 4, "the cursor shows"
    console.close()


def test_a_line_of_two_rows_has_both_of_them_in_a_short_pane(window):
    """Reported: pasted into a short pane, it was left at one row."""
    console = ConsoleView({}, window.flash, window.ctx)
    console.show()
    box = console.input
    for height in (110, 140, 200, 300):
        console.resize(700, height)
        box.setText("")
        QCoreApplication.processEvents()
        letters = 3 * box.viewport().width() // (2 * box.fontMetrics().horizontalAdvance("n"))
        box.insertPlainText("n" * letters)
        for _ in range(5):
            QCoreApplication.processEvents()
        assert box._rows() == 2
        assert box.height() == box._height_of(2), height
        assert box.verticalScrollBar().value() == 0, "its first row is in sight"
        assert box.cursorRect().top() >= box.fontMetrics().lineSpacing()
        spare = console.height() - box.height() - console.output.height()
        assert spare < 2 * box.fontMetrics().lineSpacing(), "the output has the rest"
        assert not box.verticalScrollBar().isVisible()
    console.close()
