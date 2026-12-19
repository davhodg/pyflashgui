# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""Where a raw binary starts, asked for as the file is added."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from pyflashgui.ui import fonts, icons
from pyflashgui.ui.dialog import Dialog
from pyflashgui.ui.read_dialog import parse_number


class AddressDialog(Dialog):
    def __init__(self, name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Start address")
        said = QLabel(
            f"{name} is raw binary, which holds no addresses. Say where its first byte goes."
        )
        said.setWordWrap(True)
        self.address = QLineEdit()
        self.address.setFont(fonts.mono())
        self.address.setAccessibleName("Address")
        self.address.setToolTip("Where the file starts, in hexadecimal.")
        #: Why OK did nothing, when it did nothing.
        self.problem = QLabel()
        self.problem.setWordWrap(True)

        form = QFormLayout()
        form.addRow("Address (hex):", self.address)

        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        icons.on_buttons(self.buttons)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(said)
        layout.addLayout(form)
        layout.addWidget(self.problem)
        layout.addWidget(self.buttons)
        self.address.setFocus()

    def value(self) -> int | None:
        """The address, or None if what is typed is not one."""
        address = parse_number(self.address.text())
        return address if address is not None and 0 <= address <= 0xFFFF_FFFF else None

    def _accept(self) -> None:
        if self.value() is None:
            self.problem.setText("The address wants a hexadecimal number, such as 0x08000000.")
        else:
            self.accept()
