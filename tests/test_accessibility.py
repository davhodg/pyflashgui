# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""What ACCESSIBILITY.md aims for, where a test can tell: controls with names,
controls the keyboard reaches and leaves in the order on screen, and nothing
that stays small or is cut off at large text."""

import importlib
import itertools
import pkgutil

import pytest
from PySide6.QtCore import QEvent, QPoint, QRect, Qt
from PySide6.QtGui import QAccessible, QFont, QFontDatabase
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QDialog,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QTextEdit,
    QToolButton,
    QWidget,
)
from test_flash_panes import FLASH_AT, connect, hex_file
from test_flash_panes import window as window

import pyflashgui.ui
from pyflashgui.ui import (
    address_dialog,
    crop_dialog,
    diagnostics,
    erase_dialog,
    help_menu,
    packs_dialog,
    read_dialog,
    theme,
    workspace_menu,
)
from pyflashgui.ui.dialog import Dialog
from pyflashgui.ui.pane_bar import PaneBar

CONTROLS = (
    QAbstractButton,
    QAbstractItemView,
    QAbstractSpinBox,
    QComboBox,
    QLineEdit,
    QMessageBox,
    QPlainTextEdit,
    QTextEdit,
)

#: Every dialog, and how one is made for a window.
DIALOGS = {
    address_dialog.AddressDialog: lambda w: address_dialog.AddressDialog("app.bin"),
    crop_dialog.CropDialog: lambda w: crop_dialog.CropDialog(FLASH_AT, bytes(64), 0xFF),
    diagnostics.DiagnosticsDialog: lambda w: diagnostics.DiagnosticsDialog(
        None, lambda: "a report", w.ctx
    ),
    erase_dialog.EraseDialog: lambda w: erase_dialog.EraseDialog(w.flasher.regions),
    help_menu.AboutDialog: lambda w: help_menu.AboutDialog(w),
    help_menu.LicenceDialog: lambda w: help_menu.LicenceDialog(w),
    help_menu.ManualDialog: lambda w: help_menu.ManualDialog(None),
    packs_dialog.PacksDialog: lambda w: packs_dialog.PacksDialog(w.packs, None, w.ctx),
    read_dialog.ReadDialog: lambda w: read_dialog.ReadDialog(w.flasher.regions, None, True),
    workspace_menu.ManageWorkspaces: lambda w: workspace_menu.ManageWorkspaces(None, "drive"),
}
NAMES = [kind.__name__ for kind in DIALOGS]


@pytest.fixture
def full(window, tmp_path):
    """The window, connected, with a pane of every kind and a file in Files."""
    window.files_view.add_files([hex_file(tmp_path, "app.hex", FLASH_AT, bytes(64))])
    connect(window)
    for kind in window.panes.kinds:
        if window.panes.view(kind) is None:
            window.panes.add(kind)
    return window


def test_every_dialog_is_looked_at(app):
    """A new one is added to DIALOGS, and the tests below then look at it."""
    for module in pkgutil.iter_modules(pyflashgui.ui.__path__):
        importlib.import_module(f"pyflashgui.ui.{module.name}")

    def below(kind):
        for sub in kind.__subclasses__():
            yield sub
            yield from below(sub)

    ours = {
        kind
        for kind in below(QDialog)
        if kind.__module__.startswith("pyflashgui.ui.") and not kind.__name__.startswith("_")
    }
    assert ours - {Dialog} == set(DIALOGS)


def _part_of_another(widget) -> bool:
    above = widget.parentWidget()
    return (
        isinstance(above, (QComboBox, QAbstractSpinBox, QAbstractItemView, QLineEdit))
        or above.inherits("QComboBoxPrivateContainer")
        or widget.objectName().startswith("qt_")
    )


def controls(root: QWidget) -> list[QWidget]:
    return [
        c for c in root.findChildren(QWidget) if isinstance(c, CONTROLS) and not _part_of_another(c)
    ]


def nameless(root: QWidget) -> list[tuple[str, str]]:
    return [
        (type(c).__name__, c.toolTip()[:40])
        for c in controls(root)
        if not QAccessible.queryAccessibleInterface(c).text(QAccessible.Name).strip()
    ]


def shown(app, widget: QWidget) -> QWidget:
    widget.show()
    for _ in range(3):
        app.processEvents()
    return widget


def _table_of(widget: QWidget) -> QWidget | None:
    """The table a control is in a cell of."""
    above = widget.parentWidget()
    while above is not None and not isinstance(above, QAbstractItemView):
        above = above.parentWidget()
    return above


def keeps_tab(root: QWidget) -> list[str]:
    """Tables that Tab goes round and round in, rather than leaves."""
    return [
        c.accessibleName()
        for c in controls(root)
        if isinstance(c, QAbstractItemView) and c.tabKeyNavigation()
    ]


def goes_back(root: QWidget) -> list[str]:
    """Where Tab goes up, or back along a row, to something it should have met first."""
    wanted = set(controls(root))
    chain, at = [], root.nextInFocusChain()
    while at is not root:
        if (
            at in wanted
            and at.focusPolicy() & Qt.TabFocus
            and at.isVisibleTo(root)
            and at.isEnabledTo(root)
        ):
            chain.append(at)
        at = at.nextInFocusChain()
    # Tab goes round, so a dialog is followed from the topmost thing in it, wherever
    # its focus starts: the packs dialog's is in the search box, below a button.
    if isinstance(root, QDialog) and chain:
        top = min(chain, key=lambda w: w.mapTo(root, QPoint(0, 0)).toTuple()[::-1])
        start = chain.index(top)
        chain = chain[start:] + chain[:start]

    def place(widget) -> QRect:
        if (table := _table_of(widget)) is not None:
            widget = table  # a box in a cell may be scrolled out of sight
        return QRect(widget.mapTo(root, QPoint(0, 0)), widget.size())

    def called(widget) -> str:
        name = QAccessible.queryAccessibleInterface(widget).text(QAccessible.Name)
        return f"{type(widget).__name__} {name!r}"

    wrong = []
    for before, after in itertools.pairwise(chain):
        a, b = place(before), place(after)
        above = b.bottom() < a.top() and b.left() < a.right()
        same_row = (
            a.top() <= b.center().y() <= a.bottom() or b.top() <= a.center().y() <= b.bottom()
        )
        if above or (same_row and b.right() <= a.left()):
            wrong.append(f"{called(before)} -> {called(after)}")
    return wrong


@pytest.mark.parametrize("kind", DIALOGS, ids=NAMES)
def test_every_control_in_a_dialog_has_a_name(app, window, kind):
    dialog = DIALOGS[kind](window)
    assert controls(dialog)
    assert not nameless(dialog)


@pytest.mark.parametrize("kind", DIALOGS, ids=NAMES)
def test_tab_goes_through_a_dialog_in_the_order_on_screen(app, window, kind):
    dialog = shown(app, DIALOGS[kind](window))
    assert not goes_back(dialog)
    assert not keeps_tab(dialog)
    dialog.close()


def cut_off(root: QWidget) -> list[str]:
    """Buttons, boxes and labels with less room than what is in them needs."""
    found = []
    for c in controls(root):
        if isinstance(c, QAbstractItemView | QPlainTextEdit | QTextEdit) or not c.isVisibleTo(root):
            continue
        need = c.minimumSizeHint()
        if c.width() < need.width() or c.height() < need.height():
            found.append(f"{type(c).__name__} {c.accessibleName()} {c.size()} needs {need}")
    return found


@pytest.mark.parametrize("kind", DIALOGS, ids=NAMES)
def test_nothing_in_a_dialog_is_cut_off_at_twice_the_text(app, window, kind, monkeypatch):
    # The test platform's own screen is 800 pixels square, smaller than any in use.
    monkeypatch.setattr(Dialog, "_screen", lambda _self: QRect(0, 0, 1920, 1080))
    original = QFont(app.font())
    try:
        font = QFont(original)
        font.setPointSizeF(original.pointSizeF() * 2)
        app.setFont(font)
        dialog = shown(app, DIALOGS[kind](window))
        assert not cut_off(dialog)
        dialog.close()
    finally:
        app.setFont(original)


def test_tab_goes_through_the_panes_in_the_order_on_screen(app, full):
    wrong = {}
    for kind in full.panes.kinds:
        view = full.panes.view(kind)
        view.setParent(None)
        view.resize(1800, 1000)
        shown(app, view)
        if found := goes_back(view) + keeps_tab(view):
            wrong[kind] = found
        view.hide()
    assert not wrong


def test_every_control_in_every_pane_has_a_name(full):
    """A new one without a name fails here, and is named where it is made:
    a tooltip is not a name, and nor is the hint in an empty box."""
    roots = [full, *(full.panes.view(kind) for kind in full.panes.kinds)]
    assert sum(len(controls(root)) for root in roots) > 40, "the panes were looked at"
    assert not [found for root in roots for found in nameless(root)]


def test_no_unnamed_scroll_area_is_a_stop_for_tab(full):
    assert not [
        area
        for area in full.findChildren(QScrollArea)
        if area.focusPolicy() & Qt.TabFocus and not area.accessibleName()
    ]


def test_pin_and_detach_are_reached_with_the_keyboard(app):
    bar = PaneBar()
    for button in (bar.pin, bar.move_button):
        assert button.focusPolicy() & Qt.TabFocus, button.text()


def test_what_the_toolbar_has_no_room_for_is_reached_with_the_keyboard(window):
    more = window.probe_bar.findChild(QToolButton, "qt_toolbar_ext_button")
    assert more.focusPolicy() & Qt.TabFocus and more.accessibleName()


def test_the_keyboard_can_leave_the_console(app, full):
    view = full.console
    view.setParent(None)
    shown(app, view)
    view.activateWindow()
    typed = view.input
    typed.setFocus()
    QTest.keyClick(typed, Qt.Key_Tab)
    assert not typed.text() and view.focusWidget() is not typed, "nothing to indent: it moves on"
    typed.setFocus()
    typed.setText("x")
    QTest.keyClick(typed, Qt.Key_Tab)
    assert typed.text() != "x" and view.focusWidget() is typed, "indents"
    QTest.keyClick(typed, Qt.Key_Backtab)
    assert view.focusWidget() is not typed
    view.close()


def test_every_pane_fits_a_1280_pixel_screen_at_twice_the_text(app, full):
    # The letters drawn with no screen are far wider than a real font's.
    added = QFontDatabase.addApplicationFont("C:/Windows/Fonts/segoeui.ttf")
    if added < 0:
        pytest.skip("measured in Windows' own font, which is not here")
    original = QFont(app.font())
    try:
        app.setFont(QFont("Segoe UI", 18))
        app.processEvents()
        wide = {k: full.panes.view(k).minimumSizeHint().width() for k in full.panes.kinds}
        assert {k: w for k, w in wide.items() if w > 1280} == {}
    finally:
        app.setFont(original)
        QFontDatabase.removeApplicationFont(added)


def test_a_buttons_icon_grows_with_the_text(app):
    original = app.styleSheet()
    try:
        for size in (16, 32):
            app.setStyleSheet(theme.icon_sheet(size))
            for kind in (QPushButton, QToolButton):
                button = kind()
                button.ensurePolished()
                assert button.iconSize().height() == size
    finally:
        app.setStyleSheet(original)


def test_what_is_typed_in_the_memory_panes_boxes_can_be_read_at_any_width(app, full):
    """At twice the text the row squeezed them to a few pixels."""
    view = full.panes.view("memory")
    for box in (view.goto, view.find):
        assert box.minimumWidth() > box.fontMetrics().horizontalAdvance("00000000")


def test_a_question_that_was_answered_is_not_kept_on_the_window(app, window, monkeypatch):
    """Each was kept until the window closed, and restyled with it at every change of theme."""
    monkeypatch.setattr(QMessageBox, "exec", lambda _box: QMessageBox.Cancel)
    assert not window.confirm.ask(window, "key", "Erase it?", "It cannot be undone.")
    app.sendPostedEvents(None, QEvent.DeferredDelete)
    assert not window.findChildren(QMessageBox)
