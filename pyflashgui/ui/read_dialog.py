# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Which part of a target's memory to read back.

A region of the target fills in the address and the length, and both can
still be typed over: what is wanted is as often the first few
kilobytes of a region as the whole of it.
"""

from __future__ import annotations

from collections.abc import Sequence

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from pyflashgui.core.flasher import size_text
from pyflashgui.core.memory_map import FLASH, GENERIC, Region
from pyflashgui.ui import announce, fonts, icons
from pyflashgui.ui.dialog import Dialog

OTHER = "Another range"
NO_REGIONS = (
    "The memory of this target is not known here, so say where to start and how much to read."
)


SKIP_SETUP_TIP = (
    "On connecting, SEGGER's software sets some devices up in ways that\n"
    "change them: on an S32K3 it fills the RAM. Tick this to read what a\n"
    "running program left there. Leave it unticked otherwise: on a part\n"
    "whose set-up is what lets it be read, a read without it fails."
)


def parse_number(text: str) -> int | None:
    """A hexadecimal number as somebody would type it, or None if it is not one."""
    text = text.strip().replace("_", "").replace(" ", "")
    if text.lower().startswith("0x"):
        text = text[2:]
    try:
        return int(text, 16)
    except ValueError:
        return None


class ReadDialog(Dialog):
    def __init__(
        self,
        regions: Sequence[Region],
        parent: QWidget | None = None,
        can_skip_setup: bool = False,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Read from the target")
        # Another address for the same memory would read the same bytes twice
        # over under a second name. The Cortex-M address map is half a
        # gigabyte a region: not something to offer to read whole.
        self._regions = [r for r in regions if not r.alias_of and r.kind != GENERIC]

        self.region = QComboBox()
        self.region.setAccessibleName("Region")
        for region in self._regions:
            self.region.addItem(
                f"{region.name} ({region.kind}, {size_text(region.length)} at 0x{region.start:08X})"
            )
            self.region.setItemData(
                self.region.count() - 1,
                announce.spoken(self.region.itemText(self.region.count() - 1)),
                Qt.AccessibleTextRole,
            )
        self.region.addItem(OTHER)

        self.address = QLineEdit()
        self.address.setFont(fonts.mono())
        self.address.setAccessibleName("Address")
        self.address.setToolTip("Where to start reading, in hexadecimal.")
        self.length = QLineEdit()
        self.length.setFont(fonts.mono())
        self.length.setAccessibleName("Length")
        self.length.setToolTip("How many bytes to read, in hexadecimal.")
        self.size = QLabel()

        #: Only where the backend can do it, and never ticked to begin
        #: with: on a part whose setting up is what lets it be read at
        #: all, a read without it fails.
        self.skip_setup = QCheckBox("Leave the device as it is (skip J-Link's own set-up)")
        self.skip_setup.setToolTip(SKIP_SETUP_TIP)
        self.skip_setup.setVisible(can_skip_setup)
        self._can_skip_setup = can_skip_setup

        #: Why OK did nothing, when it did nothing. In the dialog rather
        #: than in a box on top of it.
        self.problem = QLabel()
        self.problem.setWordWrap(True)

        form = QFormLayout()
        if self._regions:
            form.addRow("Region:", self.region)
        form.addRow("Address (hex):", self.address)
        form.addRow("Length (hex):", self.length)
        form.addRow("", self.size)
        if can_skip_setup:
            form.addRow("", self.skip_setup)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        icons.beside(self.buttons.button(QDialogButtonBox.Ok), icons.READ).setText("Read")
        icons.on_buttons(self.buttons)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        if not self._regions:
            hint = QLabel(NO_REGIONS)
            hint.setWordWrap(True)
            layout.addWidget(hint)
        layout.addLayout(form)
        layout.addWidget(self.problem)
        layout.addWidget(self.buttons)

        self.region.currentIndexChanged.connect(self._on_region)
        self.length.textChanged.connect(self._show_size)
        # The flash first: it is what is read back nine times in ten.
        flash = next((i for i, r in enumerate(self._regions) if r.kind == FLASH), 0)
        self.region.setCurrentIndex(flash)
        self._on_region(self.region.currentIndex())

    def _on_region(self, index: int) -> None:
        if 0 <= index < len(self._regions):
            region = self._regions[index]
            self.address.setText(f"{region.start:08X}")
            self.length.setText(f"{region.length:X}")

    def _show_size(self, _text: str = "") -> None:
        length = parse_number(self.length.text())
        self.size.setText(size_text(length) if length else "")

    def values(self) -> tuple[int, int] | None:
        """The address and the length, or None if they will not do."""
        address = parse_number(self.address.text())
        length = parse_number(self.length.text())
        if address is None or not 0 <= address <= 0xFFFF_FFFF:
            self.problem.setText("The address wants a hexadecimal number, such as 0x08000000.")
            return None
        if length is None or length <= 0:
            self.problem.setText("The length wants a hexadecimal number of bytes, such as 0x1000.")
            return None
        if address + length > 0x1_0000_0000:
            self.problem.setText("That runs past the end of a 32-bit address space.")
            return None
        self.problem.setText("")
        return address, length

    def skips_setup(self) -> bool:
        """Whether the read is to leave out the backend's own setting up."""
        return self._can_skip_setup and self.skip_setup.isChecked()

    def _accept(self) -> None:
        if self.values() is not None:
            self.accept()
