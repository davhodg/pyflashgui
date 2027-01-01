# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""What the user has agreed to before pyflashgui changes a target.

Two shapes of the same subject.

**Once, before anything, every time.**  A notice at start-up saying what the
tool is capable of, which has to be clicked through and cannot be switched off.
It is not a question about anything in particular, which is why it is the one
dialog here with no "do not ask again" on it: a notice dismissed for good on
the first afternoon is never seen again on that login -- not months later, and
not by anyone else sharing the account, as a bench computer often is. It is
also where the slow half of starting up hides -- the libraries load behind it,
so the notice costs no time at all.

**Once a session, per thing.**  Erasing and programming replace what a device
holds, and cannot be undone. Each asks before the first time, and then stays
out of the way -- a dialog on every board would be worse than useless,
because it would be dismissed unread.

The unit of "once" is the *key*, which spells out what was agreed to. Keying
the question on the target is deliberate: saying yes to programming one part
is not saying yes to another, and the wrong part chosen is exactly the
mistake the question is there to catch.

It offers to be remembered, and what "remembered" means is the interesting
part. An answer is kept **against the person who gave it, on the machine they
gave it on**, in ``QSettings`` -- never in the workspace. A workspace is a
folder made to be copied, backed up and handed to someone else, and an agreement
that travelled inside one would mean somebody else's window, on somebody else's
bench, quietly not asking. The user name is stored alongside and checked, so
that a settings store which does somehow arrive on another machine, or under
another account, asks that person for themselves.
"""

from __future__ import annotations

import getpass
import threading
import time
from collections.abc import Callable

from PySide6.QtCore import QEventLoop, QSettings, QTimer
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QMessageBox,
    QProgressDialog,
    QWidget,
)

from pyflashgui.ui import announce, icons

#: Kept outside every workspace, deliberately. See the module docstring.
AGREED_SETTING = "confirmations/agreed"
USER_SETTING = "confirmations/user"

REMEMBER_LABEL = "Do not ask me this again on this machine"
REMEMBER_TIP = (
    "Kept for you, on this computer, outside any workspace -- so it does not\n"
    "travel in a workspace handed to somebody else, and another account on\n"
    "this machine is asked for itself.\n\n"
    "Tools > Reset > Re-enable all confirmations brings them back."
)


NOTICE_TITLE = "Before you start"
#: Says what the tool can do and what to do about that, and promises nothing
#: about what it will not do. A promise in a safety notice is one a fault can
#: break, and the person who read it has stopped checking for themselves.
NOTICE = (
    "pyflashgui talks to real equipment. It is intended only for people trained and "
    "experienced in working with microcontrollers, debug probes and the equipment they "
    "are part of. It is a tool for development and the bench, and is not meant for "
    "production programming.\n\n"
    "Erasing and programming replace what a device holds, and cannot be undone. A "
    "device given the wrong file, or one that changes its protection or configuration, "
    "may not run, and may no longer be reachable through its debug port. Connecting, "
    "resetting and reading can stop or restart a device that is running, and with it "
    "whatever that device controls.\n\n"
    "Like any software, pyflashgui can have faults, so do not rely on it alone to say "
    "that a device holds what was meant. Where a mistake could hurt someone or damage "
    "equipment, keep a way to stop that equipment within reach.\n\n"
    "Provided under the Apache License 2.0, without warranty of any kind."
)


def _who() -> str:
    """The account this is being agreed by, or "" where that cannot be told."""
    try:
        return getpass.getuser()
    except Exception:  # no password database, no USERNAME: not worth failing over
        return ""


class Remembered:
    """Agreements kept between sessions, for one person on one machine.

    A thin wrapper over ``QSettings`` rather than a store of our own, because
    ``QSettings`` is already per user by construction -- the registry under
    HKEY_CURRENT_USER on Windows, the account's own config directory
    elsewhere -- which is most of what is wanted here. The user name is
    written alongside and checked on the way out, so that the one case
    ``QSettings`` does not cover, a store copied somewhere else, is covered
    too: it asks that person for themselves rather than assuming the answer
    somebody else gave.
    """

    def __init__(self, settings: QSettings | None = None, user: str | None = None) -> None:
        self._settings = settings if settings is not None else QSettings()
        self._user = _who() if user is None else user

    def keys(self) -> set[str]:
        if self._settings.value(USER_SETTING, "") != self._user:
            return set()  # somebody else's answers, which are not ours to use
        stored = self._settings.value(AGREED_SETTING, [])
        if isinstance(stored, str):  # a one-item list comes back as a string
            stored = [stored]
        return {str(key) for key in stored or []}

    def add(self, key: str) -> None:
        self._settings.setValue(USER_SETTING, self._user)
        self._settings.setValue(AGREED_SETTING, sorted(self.keys() | {key}))

    def clear(self) -> int:
        """Forget everything, so every question comes back. Returns how many."""
        how_many = len(self.keys())
        for name in (AGREED_SETTING, USER_SETTING):
            self._settings.remove(name)
        return how_many


def accept_notice(
    parent: QWidget | None = None, while_shown: Callable[[], None] | None = None
) -> bool:
    """Show the start-up notice. False means the user chose not to go on.

    Shown before the window is built rather than over the top of it, so that
    nothing can have reached for a probe before it has been read.

    **Every time, with no way to switch it off**, which is the one place in
    pyflashgui where a dialog is not offered a tick box. The per-action
    questions are answered once because they are about a thing you are doing
    on purpose; this is not a question at all. A notice dismissed for good on
    the first afternoon is never seen again on that login, including by anyone
    sharing the account, and it costs one keypress a session.

    ``while_shown`` is started on a thread of its own once the notice is on
    screen, and has finished by the time this returns True. That is where the
    slow half of starting up goes: the libraries load while somebody reads
    the notice, and the notice stays responsive while they do. Continue
    pressed before they are in shows how long it has been, rather than a
    window that is not there yet. Whatever it raises is raised here.
    """
    box = QMessageBox(
        QMessageBox.Warning,
        NOTICE_TITLE,
        NOTICE_TITLE,
        QMessageBox.Ok | QMessageBox.Cancel,
        parent,
    )
    box.setInformativeText(NOTICE)  # see Confirmations.ask for why not the title alone
    icons.beside(box.button(QMessageBox.Ok), icons.START).setText("Continue")
    icons.beside(box.button(QMessageBox.Cancel), icons.EXIT).setText("Quit")
    box.setDefaultButton(QMessageBox.Ok)
    announce.read_out(box)
    if while_shown is None:
        return box.exec() == QMessageBox.Ok
    # Painted first, then the slow work: the point is that something is on
    # screen while it happens.
    loading = Loading(while_shown)
    box.show()
    QApplication.processEvents()
    loading.start()
    ticker = QTimer(box)

    def tick() -> None:
        # A title that changes four times a second is said, or cuts off what
        # is being said, as often. The loading box says it after Continue.
        box.setWindowTitle(NOTICE_TITLE if QAccessible.isActive() else loading.title(NOTICE_TITLE))

    ticker.timeout.connect(tick)
    ticker.start(TICK_MS)
    agreed = box.exec() == QMessageBox.Ok
    ticker.stop()
    box.hide()  # shown by hand above, so not left to exec to put away
    if agreed:
        loading.wait(parent)
    return agreed


#: How often the notice and the loading box say how long it has been.
TICK_MS = 250
LOADING_TEXT = "Loading libraries -- {seconds:.0f} s"


class Loading:
    """Slow work on a thread of its own, and waiting for it with something on
    screen.

    A thread rather than the GUI thread, because an import cannot be
    interrupted to paint: seconds of libraries on the GUI thread is a notice
    that cannot be scrolled, moved or answered, which reads as a hang. Only
    imports belong here -- a Qt widget has to be made on the GUI thread.
    """

    def __init__(self, work: Callable[[], None]) -> None:
        self._work = work
        self._error: BaseException | None = None
        self._began = 0.0
        # A daemon, so that Quit pressed half way through is not held up.
        self._thread = threading.Thread(target=self._run, name="pyflashgui-loading", daemon=True)

    def _run(self) -> None:
        try:
            self._work()
        except BaseException as exc:  # handed to the GUI thread, which raises it
            self._error = exc

    def start(self) -> None:
        self._began = time.monotonic()
        self._thread.start()

    def busy(self) -> bool:
        return self._thread.is_alive()

    def seconds(self) -> float:
        return time.monotonic() - self._began

    def title(self, title: str) -> str:
        if not self.busy():
            return title
        return f"{title} ({LOADING_TEXT.format(seconds=self.seconds()).lower()})"

    def wait(self, parent: QWidget | None = None) -> None:
        """Until the work is done, saying so if it is not done already."""
        if self.busy():
            dialog = QProgressDialog(parent)
            dialog.setWindowTitle("Starting")
            dialog.setCancelButton(None)  # there is nothing to go back to
            dialog.setRange(0, 0)  # busy: how much is left is not known
            dialog.setMinimumDuration(0)
            dialog.setMinimumWidth(320)
            dialog.show()
            while self.busy():
                dialog.setLabelText(LOADING_TEXT.format(seconds=self.seconds()))
                QApplication.processEvents(QEventLoop.AllEvents, TICK_MS)
                self._thread.join(TICK_MS / 1000)
            dialog.close()
            dialog.deleteLater()
        self._thread.join()
        if self._error is not None:
            raise self._error


class Confirmations:
    """Which questions have been answered yes, this session or for good.

    ``remembered`` is what makes an answer outlive the session, and it is
    optional so that anything constructing one of these for a test, or for a
    pane of its own, gets the session-only behaviour rather than reaching into
    the real user's settings by accident.
    """

    def __init__(self, remembered: Remembered | None = None) -> None:
        self._store = remembered
        self._agreed: set[str] = set(remembered.keys()) if remembered is not None else set()

    def agreed(self, key: str) -> bool:
        return key in self._agreed

    def ask(self, parent: QWidget | None, key: str, title: str, text: str) -> bool:
        """Ask, unless this exact key has already been agreed to.

        Defaults to Cancel: these dialogs appear in the middle of doing
        something else, and the safe answer should be the one you get by
        pressing return without reading carefully.

        The tick box is offered only where there is somewhere to keep the
        answer. Offering it and then forgetting at the end of the session
        would be a promise the dialog could not keep.

        The question is the dialog's text, not only its title: a title bar is
        the part of a dialog least read, and a question kept there would
        leave Yes and Cancel under an explanation of something nobody had
        asked.
        """
        if key in self._agreed:
            return True
        box = QMessageBox(
            QMessageBox.Warning, title, title, QMessageBox.Yes | QMessageBox.Cancel, parent
        )
        box.setInformativeText(text)
        box.setDefaultButton(QMessageBox.Cancel)
        again = None
        if self._store is not None:
            again = QCheckBox(REMEMBER_LABEL)
            again.setToolTip(REMEMBER_TIP)
            box.setCheckBox(again)
        announce.read_out(box)
        answer = icons.on_buttons(box).exec()
        box.deleteLater()  # its parent would keep it until the window went
        if answer != QMessageBox.Yes:
            return False
        self._agreed.add(key)
        if again is not None and again.isChecked():
            self._store.add(key)
        return True

    def described(self) -> list[str]:
        """Each question not being asked, and for how long: for Help > Diagnostics."""
        kept = self._store.keys() if self._store is not None else set()
        return [
            f"{key}: {'for good' if key in kept else 'this session'}"
            for key in sorted(self._agreed)
        ]

    def allow(self, key: str) -> None:
        """Record agreement without asking, for a case that carries no risk."""
        self._agreed.add(key)

    def forget(self, key: str | None = None) -> None:
        """Ask again this session. What was remembered for good is untouched."""
        if key is None:
            self._agreed.clear()
        else:
            self._agreed.discard(key)

    def forget_everything(self) -> int:
        """Ask again, including the answers that were being kept for good."""
        self._agreed.clear()
        return self._store.clear() if self._store is not None else 0
