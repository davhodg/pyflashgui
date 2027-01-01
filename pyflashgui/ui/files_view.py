# SPDX-License-Identifier: Apache-2.0
# SPDX-FileCopyrightText: 2026 davhodg
"""The Files pane: the memories that are open, and the buttons that use them.

A list of what is open -- firmware files, and what has been read from a
target -- each ticked or not, with where the ticked ones land underneath, and
Erase, Program, Verify, Reset and Read beside it. A file and a read are the
same thing here: bytes at addresses, to look at, to compare and to write.
The files are kept in the workspace, so that programming a product is
choosing its workspace and pressing Program. What was read is not: it is
in memory until it is saved, and then it is a file like any other.

**A file is read again every time it is used.** It is what a build has just
written, and a list that programmed what the file held when it was added
would program yesterday's firmware without a word. The file is watched as
well, so the sizes and the memory map on screen follow each build.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QFrame,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from pyflashgui.backends.base import (
    ERASE_NONE,
    ERASE_SECTORS,
    RESET_CORE,
    RESET_DEFAULT,
    RESET_PIN,
    RESET_SYSTEM,
)
from pyflashgui.core import images
from pyflashgui.core.context import Context
from pyflashgui.core.flasher import Flasher, size_text
from pyflashgui.core.images import Image, ImageError, NeedsAddressError, Segment
from pyflashgui.core.memory_map import lay_out
from pyflashgui.ui import announce, folders, fonts, icons, keep_focus, messages
from pyflashgui.ui.address_dialog import AddressDialog
from pyflashgui.ui.buttons import SplitButton
from pyflashgui.ui.confirm import Confirmations
from pyflashgui.ui.erase_dialog import EraseDialog
from pyflashgui.ui.map_view import MapView, full_height

FILES_KEY = "files.list"

FILE, FORMAT, ADDRESS, END, SIZE = range(5)
HEADINGS = ("Name", "Source", "From", "To", "Size")

ADDRESS_TIP = (
    "Where a raw binary starts. It carries no addresses of its own, so it\n"
    "cannot be programmed until it is given one, in hexadecimal. A file that\n"
    "has its own addresses shows where its first byte goes."
)
#: How long after a file changes it is read again. A linker writes a file in
#: pieces, and reading it between two of them reads half a file.
SETTLE_MS = 300
#: The list has room for this many rows, when there is room, however few it has.
LEAST_ROWS = 3


#: Each way Reset can restart a target, as the arrow beside it offers them.
RESETS = {
    RESET_DEFAULT: (
        "Reset the usual way",
        "The way the backend resets this target unless told otherwise: for\n"
        "most, the processor asking for the whole device to be reset.",
    ),
    RESET_PIN: (
        "Reset by the reset pin",
        "Pull the device's reset line, as its reset button does. For a device\n"
        "that does not start the usual way. Needs the probe wired to the reset\n"
        "pin: some, the Raspberry Pi Debug Probe among them, are not.",
    ),
    RESET_SYSTEM: (
        "Reset by software",
        "The processor asks for the whole device to be reset (SYSRESETREQ).",
    ),
    RESET_CORE: (
        "Restart the processor only",
        "Restart the processor alone, leaving the rest of the device as it is\n"
        "and passing over any start-up code of the chip's own.",
    ),
}


@dataclass(eq=False)
class Entry:
    """One memory in the list: a file and what reading it last found, or a read.

    Each is itself and no other, however alike two are: two reads of the
    same range are two entries, and a pane shows one of them.
    """

    #: Where the file is. For what was read from a target, its name.
    path: str
    #: Where a raw binary starts, typed in. None until it has been.
    address: int | None = None
    enabled: bool = True
    image: Image | None = None
    #: Why it could not be read, when it could not.
    problem: str = ""
    #: Whether that is only that nothing has said where it starts.
    needs_address: bool = False
    #: The target it was read from, for one that was. Empty for a file.
    target: str = ""
    #: When it was read from the target, as it is shown.
    when: str = ""
    #: Whether what was read is anywhere but here. True from the moment
    #: it is read until it has been saved.
    unsaved: bool = False
    #: What it is a shorter copy of, for one made by Crop. Empty otherwise.
    cropped_from: str = ""

    @property
    def is_read(self) -> bool:
        """Whether this was read from a target, and so is held and not on disc."""
        return bool(self.target)

    @property
    def name(self) -> str:
        return self.path if self.is_read else Path(self.path).name

    def read(self) -> None:
        if self.is_read:
            return  # there is no file to read it from again
        try:
            self.image, self.problem = images.read(self.path, self.address), ""
            self.needs_address = False
        except ImageError as exc:
            self.image, self.problem = None, str(exc)
            self.needs_address = isinstance(exc, NeedsAddressError)


def parse_address(text: str) -> int | None:
    """A hexadecimal address as somebody would type it, or None if it is not one."""
    text = text.strip().replace("_", "").replace(" ", "")
    if text.lower().startswith("0x"):
        text = text[2:]
    try:
        value = int(text, 16)
    except ValueError:
        return None
    return value if 0 <= value <= 0xFFFF_FFFF else None


def save_entry(parent: QWidget, ctx: Context, entry: Entry, data: bytes | None = None) -> bool:
    """Ask where, and save what an entry holds there. Whether it was saved.

    For one that is a single run of bytes, which what is read always is.
    """
    segment = entry.image.segments[0]
    address = segment.address
    data = segment.data if data is None else data
    source = entry.target if entry.is_read else Path(entry.path).stem
    path = folders.save_file(
        parent,
        ctx,
        folders.EXPORT,
        "Save what was read" if entry.is_read and not entry.cropped_from else "Save a copy",
        images.WRITE_FILTER,
        Path.home(),
        # Where it starts and how long it is, both in hexadecimal: what
        # tells one read of a target from another, a crop from what it came
        # from, and what is needed to program a raw binary back.
        suggested=f"{source}_{address:08X}_{len(data):08X}.bin",
    )
    if not path:
        return False
    try:
        fmt = images.write(path, address, data)
    except ImageError as exc:
        ctx.events.error(f"Saving to {path} failed: {exc}")
        return False
    entry.unsaved = False
    ctx.events.good(
        f"Saved {size_text(len(data))} from 0x{address:08X} of {entry.target or entry.name} "
        f"as {fmt} in {path}."
    )
    return True


def may_discard(parent: QWidget, ctx: Context, entry: Entry, title: str) -> bool:
    """Whether a read may be let go of: asked, if it has not been saved.

    What was read is only in memory until it is saved, so letting go of
    one that has not been says so first. It can then be saved, thrown
    away, or kept; and a Save that was cancelled, or failed, has saved
    nothing, and keeps it too.
    """
    if not entry.unsaved:
        return True
    answer = messages.warning(
        parent,
        title,
        f"{entry.name} is what was read from {entry.target}, and has not been saved. "
        "Without saving, it is thrown away.",
        QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel,
        QMessageBox.Cancel,
    )
    if answer == QMessageBox.Save:
        return save_entry(parent, ctx, entry)
    return answer == QMessageBox.Discard


def share_height(whole: int, upper: int, lower: int) -> tuple[int, int]:
    """Share a height between two that want these much of it.

    What is over goes half to each. Where there is too little, one that
    wants less than half has what it wants, and the other has the rest.
    """
    if (over := whole - upper - lower) >= 0:
        upper += over // 2
        return upper, whole - upper
    half = whole // 2
    if lower <= max(half, whole - upper):
        return whole - lower, lower
    given = min(upper, half)
    return given, whole - given


class FilesView(QWidget):
    #: The list, or what is in one of its files, changed: the memory map
    #: and whatever shows an entry are out of date.
    changed = Signal()
    #: An entry is to be shown: it has just been added, or was asked for.
    opened = Signal(object)
    #: An entry has been taken off the list.
    removed = Signal(object)
    #: Two entries are to be compared: the one to show, and the one to mark
    #: it against.
    compare_requested = Signal(object, object)
    #: Read... was pressed: the window asks what to read and reads it.
    read_requested = Signal()

    def __init__(self, flasher: Flasher, ctx: Context, confirm: Confirmations) -> None:
        super().__init__()
        self.flasher = flasher
        self.ctx = ctx
        self.confirm = confirm
        self.entries: list[Entry] = []
        self._filling = False
        #: How many reads there have been, for naming the next.
        self._reads = 0
        #: Where the ticked entries land, under the list they are ticked in.
        self.map_view = MapView()

        self.table = QTableWidget(0, len(HEADINGS))
        self.table.setHorizontalHeaderLabels(HEADINGS)
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setAccessibleName("Open files and reads")
        self.table.setTabKeyNavigation(False)  # Tab leaves it; the arrows move in it
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(FILE, QHeaderView.Stretch)
        for column in (FORMAT, ADDRESS, END, SIZE):
            header.setSectionResizeMode(column, QHeaderView.ResizeToContents)
        self.table.itemChanged.connect(self._on_item_changed)
        self.table.itemSelectionChanged.connect(self._enable)
        # Once Qt is done with the click or the key that it came from.
        for moved in (self.table.itemSelectionChanged, self.table.currentCellChanged):
            moved.connect(self._keep_one_highlighted, Qt.QueuedConnection)
        self.table.itemDoubleClicked.connect(self._on_double_click)

        self.add_button = icons.beside(QPushButton("Add..."), icons.ADD)
        self.add_button.setToolTip("Add firmware files: ELF, Intel HEX, S-record or raw binary.")
        self.add_button.clicked.connect(self._add_dialog)
        self.remove_button = icons.beside(QPushButton("Remove"), icons.REMOVE)
        self.remove_button.setToolTip(
            "Take the highlighted rows off the list, whether or not they are ticked.\n"
            "Click a row to highlight it, or Ctrl+click for more than one. The Delete\n"
            "key in the list does the same. The file itself is not deleted, and a\n"
            "read that has not been saved is asked about first."
        )
        self.remove_button.clicked.connect(self.remove_selected)
        delete = QShortcut(QKeySequence(Qt.Key_Delete), self.table, self.remove_button.click)
        delete.setContext(Qt.WidgetShortcut)  # not while an address is typed in the list
        delete.setAutoRepeat(False)  # held down, it would empty the list
        self.show_button = icons.beside(QPushButton("Show"), icons.VIEW)
        self.show_button.setToolTip(
            "Show the bytes of the selected in a Memory pane. Double-clicking one\ndoes the same."
        )
        self.show_button.clicked.connect(self.show_selected)
        self.compare_button = icons.beside(QPushButton("Compare"), icons.COMPARE)
        self.compare_button.setToolTip(
            "Compare the two that are selected -- two reads, two files, or one of\n"
            "each -- and mark where they differ in a Memory pane. Nothing is read\n"
            "from the target. Ctrl+click selects a second."
        )
        self.compare_button.clicked.connect(self.compare_selected)

        #: The press that is wanted nearly every time checks what it wrote;
        #: writing without the check is under the arrow, for an image big
        #: enough that reading it all back is not worth the wait.
        self.program_button = SplitButton(
            "Program and verify",
            "Erase the sectors the ticked files and reads write to, write them, and\n"
            "read the flash back to check it holds what was written. The rest of the\n"
            "flash is kept. The target is left stopped: Reset starts it.",
            self.program,
        )
        icons.beside(self.program_button, icons.PROGRAM)
        self.program_only = self.program_button.add(
            "Program",
            "Erase the sectors written to and write, without reading the flash\n"
            "back to check it. Quicker for a large image; Verify, below, can be\n"
            "chosen after.",
            lambda: self.program(verify=False),
        )
        icons.beside(self.program_only, icons.PROGRAM)
        #: For flash erased already, with Erase...: erasing it again is time
        #: spent for nothing. Not every backend can leave erasing out.
        self.program_unerased = self.program_button.add(
            "Program without erasing",
            "Write, erasing nothing first: for flash that\n"
            "Erase... has cleared already. Flash can only be written where it is\n"
            "blank -- written over anything else it holds neither what was there\n"
            "nor what was written -- so Verify, below, after it says whether it took.",
            lambda: self.program(verify=False, erase=ERASE_NONE),
        )
        icons.beside(self.program_unerased, icons.PROGRAM)
        #: The second half of the button on its own: for a target programmed
        #: some other time, or by something else.
        self.verify_only = self.program_button.add(
            "Verify",
            "Compare what is in the target with what is ticked, changing nothing\n"
            "and restarting nothing.",
            self.verify,
        )
        icons.beside(self.verify_only, icons.VERIFY)
        self.erase_button = icons.beside(QPushButton("Erase..."), icons.ERASE)
        self.erase_button.setToolTip(
            "Erase the target's flash: all of it, some of its regions, or a range."
        )
        self.erase_button.clicked.connect(self.erase)
        #: Pressed, the way chosen last for this target, which is remembered:
        #: a device that restarts properly only one way is reset that way.
        self.reset_button = icons.beside(SplitButton("Reset", "", self.reset), icons.RESTART)
        self.reset_ways = {
            kind: self.reset_button.add(label, tip, lambda k=kind: self.reset(k))
            for kind, (label, tip) in RESETS.items()
        }
        for action in self.reset_ways.values():
            action.setCheckable(True)
        self.read_button = icons.beside(QPushButton("Read..."), icons.READ)
        self.read_button.setToolTip(
            "Read part of the target's memory back, changing nothing in the target.\n"
            "What is read joins the list, and is shown in a Memory pane of its own."
        )
        self.read_button.clicked.connect(self.read_requested.emit)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setTextVisible(True)
        self.progress.setFormat("")
        #: What is being done, beside the bar: a bar with no figure for how far
        #: along it is -- J-Link Commander gives none while it works -- cannot
        #: show any words.
        self.doing = QLabel()
        self.cancel_button = icons.beside(QPushButton("Cancel"), icons.CANCEL)
        self.cancel_button.setToolTip(
            "Stop verifying or reading. Programming is not stopped part way: that would\n"
            "leave the target holding neither the old firmware nor the new."
        )
        self.cancel_button.clicked.connect(self.flasher.cancel)

        files_row = QHBoxLayout()
        for widget in (
            self.add_button,
            self.remove_button,
            self.show_button,
            self.compare_button,
        ):
            files_row.addWidget(widget)
        files_row.addStretch(1)
        actions_row = QHBoxLayout()
        # In the order they are reached for: look at what is there, clear
        # it, write what is wanted, and start it again.
        for widget in (
            self.read_button,
            self.erase_button,
            self.program_button,
            self.reset_button,
        ):
            actions_row.addWidget(widget)
        actions_row.addStretch(1)
        # A row of its own: beside the buttons, the bar made the pane wider
        # than half the window it opens in, and the end of the row was cut off.
        progress_row = QHBoxLayout()
        progress_row.addWidget(self.doing)
        progress_row.addWidget(self.progress, 1)
        progress_row.addWidget(self.cancel_button)
        listed = QWidget()
        list_layout = QVBoxLayout(listed)
        list_layout.setContentsMargins(0, 0, 0, 0)
        list_layout.addWidget(self.table, 1)
        list_layout.addLayout(files_row)
        #: The list over the map of it, with the room shared as wanted.
        self.splitter = QSplitter(Qt.Vertical)
        self.splitter.addWidget(listed)
        # Scrolled as a whole where it is too short for all of it: squeezed, the
        # lines that say what is wrong would be cut off.
        scrolled = QScrollArea()
        scrolled.setWidgetResizable(True)
        scrolled.setFrameShape(QFrame.NoFrame)
        scrolled.setFocusPolicy(Qt.NoFocus)
        scrolled.setWidget(self.map_view)
        self.splitter.addWidget(scrolled)
        self.splitter.setChildrenCollapsible(False)
        #: Each has what it needs to show all it holds and half of what is
        #: over, until the line between them is dragged: from then on it is
        #: where it was put, the next time pyflashgui opens as well.
        self._share = QTimer(self, singleShot=True, interval=0)
        self._share.timeout.connect(self._share_room)
        self._placed_by_hand = False
        self.splitter.splitterMoved.connect(self._on_splitter_moved)
        self.map_view.laid_out.connect(self._share.start)
        layout = QVBoxLayout(self)
        layout.addWidget(self.splitter, 1)
        layout.addLayout(actions_row)
        layout.addLayout(progress_row)

        #: Reads a file again when a build writes it. Once it has settled:
        #: see SETTLE_MS.
        self._watcher = QFileSystemWatcher(self)
        self._watcher.fileChanged.connect(self._on_file_changed)
        self._changed_files: set[str] = set()
        self._settle = QTimer(self, singleShot=True, interval=SETTLE_MS)
        self._settle.timeout.connect(self._reread_changed)

        #: Takes what _say_removed added to a row's name off it again.
        self._plain_names = QTimer(self, singleShot=True, interval=1500)
        self._plain_names.timeout.connect(self._name_plainly)

        flasher.connection_changed.connect(lambda _on: self._enable())
        # Said on choosing another backend, which may not offer the same.
        flasher.regions_changed.connect(self._enable)
        flasher.busy_changed.connect(self._on_busy)
        flasher.progress.connect(self._on_progress)
        flasher.finished.connect(self._on_finished)
        flasher.memory_read.connect(self.add_read)
        self._load()
        self._enable()

    # --- the room --------------------------------------------------------------------
    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._share.start()

    def _on_splitter_moved(self, _at: int, _index: int) -> None:
        self._placed_by_hand = True

    def save_state(self) -> bytes:
        """Where the line between the list and the map was put. Empty if it was not."""
        return bytes(self.splitter.saveState()) if self._placed_by_hand else b""

    def restore_state(self, state: bytes | None) -> None:
        """Put the line back where it was. With nothing saved, the room is shared."""
        self._placed_by_hand = bool(state) and self.splitter.restoreState(state)
        self._share.start()

    def _share_room(self) -> None:
        """Share the room so that neither scrolls while the other has some to spare."""
        if self._placed_by_hand:
            return
        whole = sum(self.splitter.sizes())
        if not whole:
            return  # not on screen yet
        listed = self.splitter.widget(0)
        beside = listed.sizeHint().height() - self.table.sizeHint().height()
        upper = beside + full_height(self.table, LEAST_ROWS)
        self.splitter.setSizes(share_height(whole, upper, self.map_view.wanted_height()))

    # --- the list --------------------------------------------------------------------
    def _load(self) -> None:
        for saved in self.ctx.settings.get(FILES_KEY, []) or []:
            if not isinstance(saved, dict) or not saved.get("path"):
                continue
            address = saved.get("address")
            self.entries.append(
                Entry(
                    path=str(saved["path"]),
                    address=address if isinstance(address, int) else None,
                    enabled=bool(saved.get("enabled", True)),
                )
            )
        for entry in self.entries:
            entry.read()
            self._watch(entry.path)
        self._fill()
        self._keep_one_highlighted()

    def _save(self) -> None:
        self.ctx.settings.set(
            FILES_KEY,
            [
                {"path": e.path, "address": e.address, "enabled": e.enabled}
                for e in self.entries
                # Not what was read: there would be nothing to open next time.
                if not e.is_read
            ],
        )

    def _watch(self, path: str) -> None:
        if Path(path).exists() and path not in self._watcher.files():
            self._watcher.addPath(path)

    def add_files(self, paths: list[str], ask: bool = False) -> None:
        """Put these files on the list, each once.

        A raw binary is on it with no address. ``ask`` asks for one, as Add
        does; a script that adds files is not stopped by a question.
        """
        have = {Path(e.path) for e in self.entries if not e.is_read}
        added = []
        for path in paths:
            if Path(path) in have:
                continue
            have.add(Path(path))
            entry = Entry(path=str(path))
            entry.read()
            self.entries.append(entry)
            added.append(entry)
            self._watch(entry.path)
            if entry.image is not None:
                self.ctx.events.done(f"Added {entry.image.summary()}")
        self._changed()
        if added:
            self._highlight(len(self.entries) - 1)
        for entry in added:
            if entry.image is not None:
                self.opened.emit(entry)
            elif entry.needs_address and not (ask and self._ask_address(entry)):
                self.ctx.events.warning(
                    f"{entry.name} is raw binary, which holds no addresses: it needs the "
                    "address it starts at. Double-click it in Files to give it one."
                )

    def add_read(self, address: int, data: bytes, target: str) -> Entry:
        """Put what has just been read from a target on the list, and show it.

        Not ticked: a read is made to be looked at, and one that was
        ticked would be written back by the next Program, over whatever
        the files have for the same addresses.
        """
        self._reads += 1
        return self._add_held(f"Read {self._reads}", address, data, target)

    def add_crop(self, address: int, data: bytes, target: str, source: str) -> Entry:
        """Put a shorter copy of another entry on the list, and show it.

        Named after what it was cropped from, and not as a read: nothing was
        read from the target to make it.
        """
        base = f"{source} cropped"
        taken = {e.name for e in self.entries}
        name, count = base, 2
        while name in taken:
            name, count = f"{base} {count}", count + 1
        return self._add_held(name, address, data, target, cropped_from=source)

    def _add_held(
        self, name: str, address: int, data: bytes, target: str, cropped_from: str = ""
    ) -> Entry:
        """An entry held here and not in a file, put on the list unticked and shown."""
        entry = Entry(
            path=name,
            enabled=False,
            image=Image(name, images.BINARY, (Segment(address, data),)),
            target=target,
            when=f"{datetime.now():%H:%M:%S}",
            unsaved=True,
            cropped_from=cropped_from,
        )
        self.entries.append(entry)
        self._changed()
        self._highlight(len(self.entries) - 1)
        self.opened.emit(entry)
        return entry

    def _selected(self) -> list[int]:
        return sorted({index.row() for index in self.table.selectedIndexes()})

    def _highlight(self, row: int) -> None:
        """Have this row, and no other, be what the buttons under the list are for."""
        self.table.clearSelection()
        if row >= 0:
            self.table.setCurrentCell(row, FILE)

    def _keep_one_highlighted(self) -> None:
        """Highlight the row with the box round it, when no row is highlighted.

        A click below the rows takes the highlight off and leaves the box, and
        Tab into the list gives a row the box alone: it then looked chosen,
        with every button for it greyed.
        """
        if self.entries and not self._selected():
            self._highlight(max(self.table.currentRow(), 0))

    def remove_selected(self) -> None:
        gone, last = [], 0
        for row in reversed(self._selected()):
            entry = self.entries[row]
            if not may_discard(self, self.ctx, entry, "Remove without saving?"):
                continue
            gone.append(self.entries.pop(row))
            last = row
            if entry.path in self._watcher.files():
                self._watcher.removePath(entry.path)
        if gone:
            self._changed()
            what = gone[0].name if len(gone) == 1 else f"{len(gone)} entries"
            self._say_removed(f"{what} removed from the list.", min(last, len(self.entries) - 1))
        for entry in gone:
            self.removed.emit(entry)

    def _say_removed(self, said: str, row: int) -> None:
        """Highlight the row that is next, and have what was removed said with it.

        As part of that row's name, for the moment it is read in, and not as an
        announcement: one of those was lost to the row being read, or went on
        over the next row when somebody had already moved there.
        """
        if row < 0:
            announce.say_after_focus(self.table, f"{said} The list is empty.")
            return
        # A tick changes as the item does: this is not one.
        self._filling = True
        self.table.item(row, FILE).setData(
            Qt.AccessibleTextRole, f"{said} {self.entries[row].name}"
        )
        self._filling = False
        self._highlight(row)
        self._plain_names.start()

    def _name_plainly(self) -> None:
        self._plain_names.stop()
        self._filling = True
        for row in range(self.table.rowCount()):
            self.table.item(row, FILE).setData(Qt.AccessibleTextRole, None)
        self._filling = False

    def show_selected(self) -> None:
        for entry in [self.entries[row] for row in self._selected()]:
            self._open(entry)

    def _open(self, entry: Entry) -> None:
        """Show an entry, asking first where it starts if nothing has said."""
        if entry.needs_address:
            self._ask_address(entry)  # which shows it, once it has one
        else:
            self.opened.emit(entry)

    def compare_selected(self) -> None:
        """Compare the two selected: one is shown, marked where the other differs.

        The one shown is the read, of a read and a file: what is in the
        target is what is being looked into, and the file is what it is
        held against. Of two of a kind, it is the one higher in the list.
        """
        chosen = [self.entries[row] for row in self._selected()]
        if len(chosen) != 2:
            return
        for entry in chosen:
            if entry.needs_address and not self._ask_address(entry):
                return
            if entry.image is None:
                self.ctx.events.error(
                    f"{entry.name} cannot be read, so there is nothing to compare: {entry.problem}"
                )
                return
        shown, other = chosen
        if other.is_read and not shown.is_read:
            shown, other = other, shown
        self.compare_requested.emit(shown, other)

    def _on_double_click(self, item: QTableWidgetItem) -> None:
        # Not where a double click is how an address is typed.
        if not item.flags() & Qt.ItemIsEditable:
            self._open(self.entries[item.row()])

    def refill(self) -> None:
        """Show the list again, when something about an entry has changed."""
        self._fill()

    def may_close(self) -> bool:
        """Ask about each read that has not been saved. False at the first kept."""
        kept = not all(
            may_discard(self, self.ctx, entry, "Close without saving?")
            for entry in self.entries
            if entry.unsaved
        )
        self._fill()  # one that was saved on the way no longer says it is not
        return not kept

    def _add_dialog(self) -> None:
        path = folders.open_file(
            self,
            self.ctx,
            folders.IMAGE,
            "Add a firmware file",
            images.READ_FILTER,
            Path.home(),
        )
        if not path:
            return
        entry = next(
            (e for e in self.entries if not e.is_read and Path(e.path) == Path(path)), None
        )
        if entry is not None and entry.needs_address:
            self._ask_address(entry)
        else:
            self.add_files([path], ask=True)

    def _ask_address(self, entry: Entry) -> bool:
        """Ask where a raw binary starts. Whether it can be read now.

        Cancelled, it stays on the list without one, and is asked about again
        when something next needs it.
        """
        dialog = AddressDialog(entry.name, self)
        if dialog.exec() != QDialog.Accepted or (address := dialog.value()) is None:
            return False
        self._give_address(entry, address)
        return entry.image is not None

    def _give_address(self, entry: Entry, address: int) -> None:
        """Read a raw binary at this address. The first one it is given opens it."""
        first = entry.needs_address
        entry.address = address
        entry.read()
        opens = first and entry.image is not None
        if opens:
            self.ctx.events.done(f"Added {entry.image.summary()}")
        self._changed()
        if opens:
            self.opened.emit(entry)

    def _changed(self) -> None:
        self._save()
        self._fill()
        self.changed.emit()

    def _fill(self) -> None:
        self._filling = True
        self.table.setRowCount(len(self.entries))
        for row, entry in enumerate(self.entries):
            name = QTableWidgetItem(entry.name)
            name.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable)
            name.setCheckState(Qt.Checked if entry.enabled else Qt.Unchecked)
            image = entry.image
            if entry.cropped_from:
                source = f"cropped from {entry.cropped_from}"
                source += ", not saved" if entry.unsaved else ""
                name.setToolTip(
                    f"A shorter copy of {entry.cropped_from}, made by Crop. Ticked, it is "
                    "written by Program like a file."
                )
            elif entry.is_read:
                source = f"{entry.target}, read {entry.when}"
                source += ", not saved" if entry.unsaved else ""
                name.setToolTip(
                    f"Read from {entry.target} at {entry.when}. Ticked, it is written "
                    "by Program like a file."
                )
            else:
                source = image.format if image else "Not read"
                name.setToolTip(entry.path)
            format_item = QTableWidgetItem(source)
            size = QTableWidgetItem(size_text(image.size) if image else "")
            end = QTableWidgetItem(
                f"{max(s.end for s in image.segments) - 1:08X}" if image and image.segments else ""
            )
            end.setFont(fonts.mono())
            announce.name_cell(end)
            needs_address = entry.needs_address or (
                image is None and images.looks_binary(entry.path)
            )
            is_binary = not entry.is_read and (
                (image is not None and image.format == images.BINARY) or needs_address
            )
            if image is not None:
                address = QTableWidgetItem(f"{image.address:08X}")
            else:
                address = QTableWidgetItem("" if entry.address is None else f"{entry.address:08X}")
            address.setFont(fonts.mono())
            announce.name_cell(address)
            address.setToolTip(ADDRESS_TIP)
            flags = Qt.ItemIsEnabled | Qt.ItemIsSelectable
            address.setFlags(flags | Qt.ItemIsEditable if is_binary else flags)
            for item in (format_item, end, size):
                item.setFlags(flags)
            if entry.problem:
                # In words in the row, and whole in the tooltip: a row that
                # only turned a colour would not say what was wrong with it.
                format_item.setText("Needs an address" if entry.needs_address else "Cannot be read")
                for item in (name, format_item, address, end, size):
                    item.setToolTip(f"{entry.path}\n\n{entry.problem}")
            for column, item in enumerate((name, format_item, address, end, size)):
                self.table.setItem(row, column, item)
        self._filling = False
        self._enable()
        self._share.start()

    def _on_item_changed(self, item: QTableWidgetItem) -> None:
        if self._filling:
            return
        entry = self.entries[item.row()]
        if item.column() == FILE:
            enabled = item.checkState() == Qt.Checked
            if enabled != entry.enabled:
                entry.enabled = enabled
                announce.say_tick(self.table, enabled)
                self._save()
                self._enable()  # Program wants something ticked
                self.changed.emit()
        elif item.column() == ADDRESS:
            address = parse_address(item.text())
            if address is None:
                self.ctx.events.warning(
                    f"{item.text()!r} is not an address: it wants hexadecimal, such as 0x08000000."
                )
            else:
                self._give_address(entry, address)
                return
            # Filled again, so the cell shows what is kept and not what was typed.
            self._changed()

    # --- following the files on disc -------------------------------------------------
    def _on_file_changed(self, path: str) -> None:
        self._changed_files.add(path)
        self._settle.start()

    def _reread_changed(self) -> None:
        paths, self._changed_files = self._changed_files, set()
        for entry in self.entries:
            if entry.path in paths:
                entry.read()
                # A build that replaces the file, rather than writing over
                # it, takes the watch away with the old one.
                self._watch(entry.path)
        self._fill()
        self.changed.emit()

    # --- what is to be programmed ----------------------------------------------------
    def loaded(self) -> list[Image]:
        """What is ticked, the files as they were last read, for the memory map."""
        return [e.image for e in self.entries if e.enabled and e.image is not None]

    def reread(self, ask: bool = False) -> list[Image] | None:
        """What is ticked, the files read now. None, having said why, if one cannot be.

        ``ask`` asks where a raw binary starts if nothing has said, as the
        buttons do; a script is told that it cannot be read.
        """
        ticked = [e for e in self.entries if e.enabled]
        for entry in ticked:
            entry.read()
            if ask and entry.needs_address and not self._ask_address(entry):
                break
        self._fill()
        self.changed.emit()
        failed = [e for e in ticked if e.image is None]
        for entry in failed:
            self.ctx.events.error(f"{entry.name} cannot be read: {entry.problem}")
        return None if failed else [e.image for e in ticked]

    # --- the buttons -----------------------------------------------------------------
    def _may(self, key: str, title: str, text: str) -> bool:
        """Ask before changing a target, once a session for each target."""
        if self.flasher.backend.name == "simulated":
            return True  # nothing real is on the end of it
        return self.confirm.ask(self, f"{key}:{self.flasher.target}", title, text)

    def program(self, verify: bool = True, erase: str = ERASE_SECTORS) -> None:
        """Write what is ticked, and check it unless told not to.

        Only the sectors written to are erased, or none of it where the flash
        was erased beforehand: all of the flash is Erase..., asked for by
        name. The target is left as programming leaves it, stopped: starting
        it is Reset's to do, when whoever is at the board is ready for it.
        """
        if (files := self.reread(ask=True)) is None:
            return
        if not files:
            self.ctx.events.warning("There is nothing to program: nothing is ticked.")
            return
        # Checked against the target that is actually connected, with the
        # bytes that were just read: the same check the Memory Map shows.
        layout = lay_out(files, self.flasher.regions, self.flasher.backend.map_is_complete)
        for problem in layout.problems:
            self.ctx.events.post(problem.message, problem.level)
        if not layout.programmable:
            self.ctx.events.error("Not programmed: the Memory Map says what is wrong.")
            return
        if self.may_program():
            self.flasher.program(files, erase=erase, verify=verify, reset=False)

    def may_program(self) -> bool:
        """Ask whether to program the target. A script is asked the same."""
        target = self.flasher.target
        return self._may(
            "program",
            f"Program {target}?",
            f"This replaces what {target} holds in the sectors that what is ticked writes "
            "to. It cannot be undone.",
        )

    def reset(self, kind: str | None = None) -> None:
        """Restart the target: this way, which is remembered, or the way chosen last."""
        if kind is None:
            kind = self.reset_kind()
        else:
            self.ctx.settings.set(self._reset_key(), kind)
            self._show_reset_kind()
        self.flasher.reset(kind=kind)

    def reset_kind(self) -> str:
        """The way Reset restarts the target now: the one chosen last for it."""
        kinds = self.flasher.backend.reset_kinds
        chosen = str(self.ctx.settings.get(self._reset_key(), "") or "")
        return chosen if chosen in kinds else kinds[0]

    def _reset_key(self) -> str:
        return f"reset.{self.flasher.backend.name}.{self.flasher.target}"

    def _show_reset_kind(self) -> None:
        kinds, current = self.flasher.backend.reset_kinds, self.reset_kind()
        for kind, action in self.reset_ways.items():
            action.setVisible(kind in kinds)
            action.setChecked(kind == current)
        label = RESETS[current][0]
        self.reset_button.setToolTip(
            f"Restart the target: {label[0].lower()}{label[1:]}. Programming leaves it\n"
            "stopped, and this starts it. The arrow has the other ways; the one\n"
            "chosen there is used from then on for this target."
        )

    def verify(self) -> None:
        if (files := self.reread(ask=True)) is not None:
            self.flasher.verify(files)

    def erase(self) -> None:
        """Ask how much to erase, ask whether to, and erase it."""
        dialog = EraseDialog(self.flasher.regions, self)
        if dialog.exec() != EraseDialog.Accepted:
            return
        ok, ranges = dialog.chosen()
        if ok and self.may_erase(ranges):
            self.flasher.erase(ranges)

    def may_erase(self, ranges: list[tuple[int, int]] | None) -> bool:
        """Ask whether to erase these ranges, or all of the flash for None."""
        target = self.flasher.target
        if ranges is None:
            title = f"Erase all of the flash of {target}?"
            text = (
                "Everything it holds is lost, and it will not run until it is "
                "programmed again. It cannot be undone."
            )
        else:
            title = f"Erase part of the flash of {target}?"
            spans = ", ".join(f"0x{a:08X} to 0x{a + n - 1:08X}" for a, n in ranges)
            text = (
                f"What is in {spans} is lost, with the rest of every sector those "
                "addresses fall in. It cannot be undone."
            )
        return self._may("erase", title, text)

    # --- following the flasher -------------------------------------------------------
    def _enable(self) -> None:
        connected, busy = self.flasher.connected, self.flasher.busy
        ready = connected and not busy
        ticked = any(e.enabled for e in self.entries)
        for button, on in (
            (self.program_button, ready and ticked),
            (self.erase_button, ready),
            (self.reset_button, ready),
            (self.read_button, ready),
        ):
            keep_focus.set_enabled(button, on, for_now=busy)
        self.program_unerased.setVisible(self.flasher.backend.can_skip_erase)
        self._show_reset_kind()
        self.cancel_button.setEnabled(busy)
        self.add_button.setEnabled(not busy)
        self.remove_button.setEnabled(not busy and bool(self.table.selectedIndexes()))
        self.show_button.setEnabled(bool(self.table.selectedIndexes()))
        self.compare_button.setEnabled(len(self._selected()) == 2)

    def _on_busy(self, busy: bool) -> None:
        if busy:
            # Moving, with no figure, until something says how far along
            # it is: a backend that cannot say would otherwise show a
            # bar stuck at nothing for as long as programming took.
            self.progress.setRange(0, 0)
        else:
            self.progress.setRange(0, 1000)
            self.progress.setValue(0)
            self.progress.setFormat("")
            self.doing.setText("")
        self._enable()

    def _on_progress(self, label: str, fraction: float) -> None:
        # The word as well as the bar: a bar alone does not say which of
        # erasing, programming and verifying it is part way through.
        self.doing.setText(f"{label}...")
        if fraction <= 0.0:
            # Started, with nothing yet to show for it: moving, with no figure,
            # rather than the last stage's 100% while this one runs.
            self.progress.setRange(0, 0)
            self.progress.setFormat("")
            return
        self.progress.setRange(0, 1000)
        self.progress.setValue(round(fraction * 1000))
        self.progress.setFormat("%p%")

    def _on_finished(self, _name: str, _ok: bool) -> None:
        self._enable()
