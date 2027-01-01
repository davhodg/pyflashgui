# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Tools > Settings > Theme: light, dark, or whatever the system is set to."""

import pytest
from PySide6.QtCore import QCoreApplication, QSettings, Qt
from PySide6.QtGui import QFont, QFontMetrics, QPalette
from PySide6.QtWidgets import (
    QCheckBox,
    QStyle,
    QStyleOptionButton,
    QStyleOptionViewItem,
    QTreeWidget,
    QTreeWidgetItem,
)

from pyflashgui.ui import fonts, theme


@pytest.fixture
def settings(tmp_path):
    """Settings of their own, so no test touches the real user's."""
    return QSettings(str(tmp_path / "theme.ini"), QSettings.IniFormat)


class Hints:
    """Stands in for QStyleHints, recording what it was asked for. The
    offscreen platform the tests run on has no colour scheme to change."""

    def __init__(self, system):
        self.asked = []
        self.system = system
        self.scheme = system
        self.colorSchemeChanged = self  # connected to, and never emitted here

    def connect(self, _slot):
        pass

    def setColorScheme(self, scheme):
        self.asked.append(scheme)
        self.scheme = scheme

    def unsetColorScheme(self):
        self.asked.append("system")
        self.scheme = self.system

    def colorScheme(self):
        return self.scheme


class Style:
    def __init__(self, name):
        self._name = name

    def name(self):
        return self._name


class App:
    """A system set to light or dark, with the native style Qt chose for it."""

    def __init__(self, style="windows11", system=Qt.ColorScheme.Light):
        self.hints = Hints(system)
        self.fontChanged = Hints(system)
        self._style = Style(style)
        self._sheet = ""

    def styleSheet(self):
        return self._sheet

    def setStyleSheet(self, sheet):
        self._sheet = sheet

    def styleHints(self):
        return self.hints

    def style(self):
        return self._style

    def setStyle(self, name):
        self._style = Style(name.lower())

    def font(self):
        from PySide6.QtWidgets import QApplication

        return QApplication.font()

    def palette(self):
        return QPalette()

    def setPalette(self, palette, kind):
        self.palettes = {kind: palette}


@pytest.mark.parametrize(
    ("choice", "asked"),
    [
        (theme.LIGHT, Qt.ColorScheme.Light),
        (theme.DARK, Qt.ColorScheme.Dark),
        (theme.SYSTEM, "system"),
    ],
)
def test_each_choice_asks_qt_for_its_scheme(choice, asked, app):
    app = App()
    theme.apply(choice, app)
    assert app.hints.asked == [asked]


def test_nothing_chosen_is_the_system(settings):
    assert theme.chosen(settings) == theme.SYSTEM


def test_a_choice_is_remembered(settings, app):
    theme.choose(theme.DARK, settings, App())
    assert theme.chosen(settings) == theme.DARK


# --- a native style that cannot draw dark --------------------------------------------------
@pytest.mark.parametrize("choice", [theme.SYSTEM, theme.LIGHT, theme.DARK])
def test_windows_10_uses_fusion_whatever_is_chosen(choice, app):
    """Reported: on Windows 10 Qt's native style stays light whatever is asked
    for, so choosing Dark did nothing. Fusion for light as well as dark, so that
    switching changes colours and never the controls' shapes."""
    app = App(style="windowsvista")
    theme.apply(choice, app)
    assert app.style().name() == "fusion"


def test_switching_on_windows_10_changes_colours_not_the_style(app):
    app = App(style="windowsvista")
    theme.apply(theme.DARK, app)
    theme.apply(theme.LIGHT, app)
    assert app.style().name() == "fusion"
    assert app.hints.asked[-1] == Qt.ColorScheme.Light


def drawn_here(app) -> bool:
    """Whether the tick is pyflashgui's own, rather than the style's."""
    return "::indicator:checked" in app.styleSheet()


def test_unticked_boxes_are_outlined_where_the_dark_style_hides_them(app):
    """Reported on Windows 10 in the dark: a tick box in a list could not be
    seen until it was ticked. Fusion draws it a shade darker than what is
    behind it."""
    app = App(style="windowsvista")
    theme.apply(theme.DARK, app)
    assert drawn_here(app)
    assert "QCheckBox::indicator" in app.styleSheet()

    theme.apply(theme.LIGHT, app)
    assert not drawn_here(app), "in the light it is drawn well enough"
    assert "QCheckBox::indicator" in app.styleSheet()
    assert app.style().name() == "fusion", "and the style is still the one it was"

    theme.apply(theme.DARK, app)
    assert drawn_here(app)


def test_a_style_that_draws_them_itself_is_left_alone(app):
    app = App(style="macos", system=Qt.ColorScheme.Dark)
    theme.apply(theme.DARK, app)
    assert not drawn_here(app)
    assert "QCheckBox::indicator" in app.styleSheet()


@pytest.mark.parametrize("choice", [theme.LIGHT, theme.DARK])
def test_windows_11_has_its_tick_drawn_here(choice, app):
    """Its own is the same size however large the box is."""
    app = App(style="windows11")
    theme.apply(choice, app)
    assert drawn_here(app)


def _tick_across(app, size):
    """How wide the tick in a box of this size is drawn."""
    app.setStyleSheet(theme.tick_box_sheet(size, size, "fusion", True))
    box = QCheckBox()
    box.setChecked(True)
    box.resize(box.sizeHint())
    image = box.grab().toImage()
    fill = box.palette().accent().color().name()
    marked = [
        x
        for x in range(3, size - 3)
        for y in range(3, size - 3)
        if image.pixelColor(x, y).name() != fill
    ]
    return max(marked) - min(marked)


def test_the_tick_grows_with_its_box(app):
    """Reported: the box grew with the text and the tick in it did not."""
    original = app.styleSheet()
    try:
        assert _tick_across(app, 32) >= 1.6 * _tick_across(app, 16)
    finally:
        app.setStyleSheet(original)


@pytest.mark.parametrize("scale", [1, 1.5, 2])
@pytest.mark.parametrize("choice", [theme.LIGHT, theme.DARK])
def test_a_box_in_a_list_fits_its_row(app, monkeypatch, choice, scale):
    """Reported: rows are as tall as their text, and a taller box was cut off."""
    monkeypatch.setattr(theme, "opaque_cell_editors", lambda: None)
    original_font, original_sheet = QFont(app.font()), app.styleSheet()
    try:
        font = QFont(original_font)
        font.setPointSizeF(original_font.pointSizeF() * scale)
        app.setFont(font)
        theme.apply(choice, app)
        for own in (app.font(), fonts.mono()):
            tree = QTreeWidget()
            tree.setFont(own)
            item = QTreeWidgetItem(["x"])
            item.setCheckState(0, Qt.Checked)
            tree.addTopLevelItem(item)
            option = QStyleOptionViewItem()
            option.initFrom(tree)
            option.features |= QStyleOptionViewItem.HasCheckIndicator
            option.rect = tree.visualItemRect(item)
            box = tree.style().subElementRect(QStyle.SE_ItemViewItemCheckIndicator, option, tree)
            assert 0 < box.height() <= option.rect.height()
    finally:
        theme.apply(theme.SYSTEM, app)
        app.setFont(original_font)
        app.setStyleSheet(original_sheet)


@pytest.mark.parametrize("choice", [theme.SYSTEM, theme.LIGHT, theme.DARK])
def test_a_native_style_that_can_be_dark_is_kept(choice, app):
    app = App(style="windows11")
    theme.apply(choice, app)
    assert app.style().name() == "windows11"


def test_all_tick_box_indicators_follow_application_font(app, monkeypatch):
    """The application-wide rule tracks font changes for every kind of tick box."""
    monkeypatch.setattr(theme, "opaque_cell_editors", lambda: None)
    original_font = QFont(app.font())
    original_sheet = app.styleSheet()
    try:
        theme.apply(theme.SYSTEM, app)
        checkbox = QCheckBox()
        for scale in (1, 2):
            font = QFont(original_font)
            font.setPointSizeF(original_font.pointSizeF() * scale)
            app.setFont(font)
            QCoreApplication.processEvents()

            size = QFontMetrics(app.font()).height()
            option = QStyleOptionButton()
            option.initFrom(checkbox)
            indicator = checkbox.style().subElementRect(
                QStyle.SubElement.SE_CheckBoxIndicator, option, checkbox
            )
            assert (indicator.width(), indicator.height()) == (size, size)
            for selector in (
                "QCheckBox::indicator",
                "QAbstractItemView::indicator",
                "QGroupBox::indicator",
            ):
                assert selector in app.styleSheet()
    finally:
        app.setFont(original_font)
        app.setStyleSheet(original_sheet)


def test_a_value_it_does_not_know_is_the_system(settings):
    settings.setValue(theme.SETTING, "sepia")
    assert theme.chosen(settings) == theme.SYSTEM


def test_the_menu_offers_three_with_the_current_one_ticked(app, settings):
    settings.setValue(theme.SETTING, theme.LIGHT)
    menu = theme.menu(None, settings)
    actions = [a for a in menu.actions() if a.isCheckable()]
    assert [a.data() for a in actions] == [theme.SYSTEM, theme.LIGHT, theme.DARK]
    assert [a.isChecked() for a in actions] == [False, True, False]


def test_picking_one_applies_and_remembers_it(app, settings, monkeypatch):
    applied = []
    monkeypatch.setattr(theme, "apply", lambda choice, app=None: applied.append(choice))
    menu = theme.menu(None, settings)
    dark = next(a for a in menu.actions() if a.data() == theme.DARK)
    dark.trigger()
    assert applied == [theme.DARK]
    assert theme.chosen(settings) == theme.DARK
    assert dark.isChecked() and sum(a.isChecked() for a in menu.actions()) == 1


def test_it_is_under_tools_settings(app, tmp_path, monkeypatch):
    monkeypatch.setenv("PYFLASHGUI_HOME", str(tmp_path))
    QSettings().clear()
    from pyflashgui.ui.main_window import MainWindow

    window = MainWindow()
    tools = next(a.menu() for a in window.menuBar().actions() if a.text() == "&Tools")
    assert window.settings_menu.menuAction() in tools.actions()
    assert window.theme_menu.menuAction() in window.settings_menu.actions()
    window.close()


# --- the style in use ---------------------------------------------------------------------
@pytest.mark.parametrize(
    ("native", "shown"),
    [("windows11", "Windows 11"), ("windowsvista", "Fusion"), ("macos", "macOS")],
)
def test_the_style_in_use_is_named(native, shown, app):
    """Windows 10's native style is replaced, so it is Fusion that is named."""
    app = App(style=native)
    theme.apply(theme.SYSTEM, app)
    assert theme.style_name(app) == shown


def test_a_style_it_does_not_know_is_named_as_qt_names_it(app):
    app = App(style="breeze")
    theme.apply(theme.SYSTEM, app)
    assert theme.style_name(app) == "breeze"


def test_the_style_is_named_under_the_dark_tick_box_outline(app):
    """In the dark on Windows 10 a style sheet is set, and the application's
    style is then no longer the one to ask: the one noted before is named."""
    app = App(style="windowsvista")
    theme.apply(theme.DARK, app)
    assert drawn_here(app)
    app._style = Style("stylesheet proxy")
    assert theme.style_name(app) == "Fusion"


def test_matching_the_system_says_what_the_system_gave(settings, app):
    dark, light = App(system=Qt.ColorScheme.Dark), App(system=Qt.ColorScheme.Light)
    assert theme.describe(settings, dark) == "Match the system (dark)"
    assert theme.describe(settings, light) == "Match the system (light)"
    settings.setValue(theme.SETTING, theme.DARK)
    assert theme.describe(settings, dark) == theme.describe(settings, light) == "Dark"


def test_the_menu_shows_the_style_greyed_out_below_the_choices(app, settings):
    menu = theme.menu(None, settings)
    style = menu.style_action
    assert menu.actions()[-1] is style
    assert not style.isEnabled() and not style.isCheckable()
    assert theme.style_name() in style.text()
    assert theme.style_name() in menu.menuAction().toolTip(), "reachable without a mouse"


# --- cells typed into ---------------------------------------------------------------------
# --- cells typed into ---------------------------------------------------------------------
#: A style sheet of the kind the theme may set for the whole application.
SOME_APP_SHEET = "QCheckBox::indicator { width: 30px; height: 30px; }"


@pytest.fixture
def windows_11_style(app):
    """The style in which a cell's editor showed the old value through: for
    the test, and the application's own style and sheet back afterwards."""
    from PySide6.QtWidgets import QStyleFactory

    if "windows11" not in [key.lower() for key in QStyleFactory.keys()]:
        pytest.skip("the Windows 11 style is only on Windows")
    style, sheet = app.style().name(), app.styleSheet()
    app.setStyle("windows11")
    yield
    app.setStyleSheet(sheet)
    app.setStyle(style)


@pytest.fixture
def hides_the_cell(app):
    """Whether a cell's editor, opened and emptied, hides the value under it.

    The cell is looked at with its value there and again with the value
    taken away underneath -- quietly, so the pane does not react to it --
    and the editor hides it if the two look the same. The caret is kept
    from blinking between the two looks.
    """
    from PySide6.QtWidgets import QLineEdit

    flash = app.cursorFlashTime()
    app.setCursorFlashTime(0)

    def check(view, index) -> bool:
        view.scrollTo(index)
        assert not view.visualRect(index).isEmpty(), "a cell on screen to look at"
        view.edit(index)
        app.processEvents()
        view.findChild(QLineEdit).clear()
        app.processEvents()
        rect = view.visualRect(index).adjusted(4, 2, -4, -2)

        def look():
            return view.viewport().grab().toImage().copy(rect)

        model = view.model()
        old = model.data(index)
        over_the_value = look()
        model.blockSignals(True)
        model.setData(index, "")
        model.blockSignals(False)
        over_nothing = look()
        model.blockSignals(True)
        model.setData(index, old)
        model.blockSignals(False)
        assert over_the_value is not None and old, "a value to hide"
        return over_the_value == over_nothing

    yield check
    app.setCursorFlashTime(flash)


@pytest.mark.parametrize("sheet", ["", SOME_APP_SHEET], ids=["no app sheet", "an app sheet"])
@pytest.mark.parametrize("view", ["tree", "table"])
def test_a_cell_typed_into_hides_the_value_it_is_over(
    app, windows_11_style, hides_the_cell, view, sheet
):
    """Reported: in the Windows 11 style the old value showed through under
    the new one, since the box typed into painted no background of its own.
    Then again once the application had a style sheet, which turns off the
    background the editor was asked to paint."""
    from PySide6.QtWidgets import QTableWidget, QTableWidgetItem, QTreeWidget, QTreeWidgetItem

    theme.opaque_cell_editors()
    app.setStyleSheet(sheet)
    if view == "tree":
        widget = QTreeWidget()
        widget.setHeaderHidden(True)
        item = QTreeWidgetItem(["WWWWWWWWWWWW"])
        item.setFlags(item.flags() | Qt.ItemIsEditable)
        widget.addTopLevelItem(item)
        index = widget.indexFromItem(item, 0)
    else:
        widget = QTableWidget(1, 1)
        widget.setItem(0, 0, QTableWidgetItem("WWWWWWWWWWWW"))
        index = widget.model().index(0, 0)
    widget.resize(300, 120)
    widget.show()
    assert hides_the_cell(widget, index)
    widget.close()
