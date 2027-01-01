[&larr; Contents](manual.md)

# Changes

What each version of pyflashgui added, changed and fixed, newest first. The format is [Keep a
Changelog](https://keepachangelog.com/en/1.1.0/), and versions are numbered as [Semantic
Versioning](https://semver.org/spec/v2.0.0.html) describes. *Unreleased* is what has been done
since the last version, and comes out in the next one.

## [Unreleased]

### Added

- **Python 3.15 on Windows.** hidapi, which pyOCD needs there, has a ready-made download for it
  from 0.16.0, so nothing has to be built. The launcher in a Git clone chooses it first.

- **Ctrl+F1** shows the tooltip of whatever has the keyboard focus, in any window and in an open
  menu; **Ctrl+Shift+F1** lists the greyed controls near it and explains each. Both are in
  the *Help* menu.
- A screen reader says warnings, errors and the end of what was asked for, and every control has
  a name it can say.
- A screen reader says the first sentence of a control's tooltip rather than all of it at every
  Tab, and reads out what Ctrl+F1 and Ctrl+Shift+F1 show.
- A line is drawn round the list, text or tabs with the focus once the keyboard is used.
- The Event Log says when a script is run, with its path.
- The **Delete** key in the Files list takes the highlighted rows off it, as **Remove** does. What
  has just been added or read is highlighted, and the tooltip says which rows go.

### Changed

- A warning's line in the Event Log begins *Warning:* and an error's *Error:*, as well as being
  coloured.
- Tick boxes, the tick in them and the icons on buttons grow with the system's text size, and
  dialogs open tall enough for it.
- **Connect** stays in sight at large text: the boxes before it in the toolbar narrow when room is
  short, and *Stop when connecting* is after it.
- The lowest versions of the libraries pyflashgui needs are the ones it is tested with, among them PySide6 6.12.1 and pyOCD 0.47.
- The speed box shows only the speed, and its list says which is the default.
- **Opening the list of probes always looks again** for what is plugged in, and says so in the list
  while it does. *Find probes*, which did the same, has gone.
- **Adding a raw binary asks where it starts.** It went on the list as *Cannot be read*, with
  only a tooltip to say that it wanted an address. Cancelled, it is on the list as *Needs an
  address*, and is asked about again when it is shown, compared, programmed or verified. Once it
  has one it opens in a Memory pane like any other file.
- **The list in the Files pane and the memory map under it share the height by what each holds**,
  so that neither scrolls while the other has room to spare, and what is over goes half to each.
  Dragging the line between them puts it where it is wanted, and it is there the next time as
  well, until *View > Reset layout*. In a short window the map scrolls, where what it says was wrong used to
  be cut off.

### Fixed

- *Pin* and *Detach* on a floating pane, and the arrow at the end of the toolbar, are reached with
  Tab, and Tab leaves the tables and the Python Console's empty box, where it went round and
  round. Shift+Tab leaves the box when it is not empty.
- Coloured text already on screen keeps to a shade that can be read when the theme is changed.
- **The window stopped for seconds, or most of a minute, with a screen reader running** and a large
  file or read open. In a Memory pane a screen reader is now given the row the keyboard is on, each
  part after the heading of its column.
- From the keyboard, the button pressed keeps the focus while what it started is done: **Connect**
  went on to the Files pane, so that *Connected* was not heard and **Disconnect** had to be found.
  Nor does the button go behind the toolbar's arrow as it connects.
- The highlighted rows of a list still look highlighted when something else has the focus, and in
  the Files list one always is: a click below the rows left every button for them greyed.
- A screen reader says *Checked* or *Not checked* as a tick in a list is changed, and what has been
  removed from the Files list. It also says what Find and *Go to address* come to, files added or
  written, and workspaces renamed or deleted.
- A screen reader is given addresses digit by digit: `10000000` was said as ten million.
- The box for the target has a name a screen reader can say.
- A screen reader says the text of the notice at the start and of every question and message, where
  it said only the title and the button, and says the program's name as words.
- **Alt+Down** or **F4** opens what is under the arrow beside **Program and verify** and **Reset**,
  which only the mouse could open.
- **Ctrl+G** in a Memory pane goes to the address box. On Windows it did nothing.
- **Shift+F3** in a Memory pane selects only what it found, where it selected every row between.
- The memory map counted addresses that two files both write to once for each file, so that a
  region could be said to be more than full.
- **Reset starts every core of the target through pyOCD**, where it was stopped beforehand, as
  connecting and programming leave it. On an RP2350, which has two, only the first was started,
  and firmware that uses both did not run until it was disconnected.
- Restarting the processor only, through pyOCD, is refused where the processor has no such reset,
  as most but the Cortex-M3, M4 and M7 have not. It did nothing there, and was said to have been
  done.
- A target or a probe that has gone is disconnected, and said to have been, when something fails
  because of it. pyflashgui went on showing it as connected.
- **Program and verify** is available as soon as a file is ticked, and not once nothing is. It
  followed the ticks only when a row was selected.
- An error of pyOCD's that says nothing after its colon is left out of the Event Log, and is
  still in *Help > Diagnostics*.
- A line too long for the box in the Python Console is folded, and the box grows to show it
  as far as the pane has room. It brought up scrollbars, which covered the line.
- A reset by the reset pin that does not reach a stopped target, the probe not being wired to
  the pin, is said to have failed.

## [0.2.7] - 2026-12-13

### Changed

- **Addresses in sentences start with `0x`**: in the Event Log, in messages, in the dialogs and
  in *Help > Diagnostics*. Table columns and the names offered for files are as they were.
- A file's line in the Event Log says where each segment starts and ends, rather than where it
  starts in hexadecimal and how long it is in decimal.
- The boxes for an address, a start or a length in Read, Erase and Crop are labelled *(hex)*,
  and so are **Go to** and the **Bytes** choice of **Find** in a Memory pane.
- In the Python Console, `flash.regions` shows addresses and sizes in hexadecimal.
- A whole number of KiB or MiB is written without a decimal place: 256 KiB, not 256.0 KiB.

## [0.2.6] - 2026-12-05

### Added

- **macOS, and Linux on ARM64**, as supported systems, with Python 3.14: macOS on Apple
  silicon or Intel, installed with pip, and Linux on ARM64 such as a Raspberry Pi with a 64-bit
  system. The README lists the Python versions for each system. CI tests them for each release.

### Fixed

- On macOS, looking for probes no longer stops pyflashgui with an illegal instruction: hidapi
  is started from the window's own thread before anything is looked for in the background.

## [0.2.5] - 2026-11-19

### Changed

- Questions, and ideas not yet ready to be a feature request, are issues: *Question or idea*
  is a form of its own when opening one, in place of the project's Discussions.

## [0.2.4] - 2026-11-19

### Added

- **Save all...** on the right-click of the Event Log and the Python Console's output,
  after Select All: writes all of it to a text file.

### Changed

- The Python Console has no **Clear** button: *Clear all* on a right-click in its output
  does the same. *Clear* on the right-click of the console and the Event Log is *Clear all*,
  since it empties the whole pane, not what is selected as Copy beside it does.
- The manual's front page is its contents and nothing else. What was on it has pages of its
  own -- *Getting started*, *The window* and *Workspaces* -- and *Uninstalling* is a page of
  the manual rather than a section of the README.

## [0.2.3] - 2026-11-12

### Added

- **Icons beside the words** on common buttons and menu items -- Connect, Find probes,
  Program and verify, Erase, Read, Reset, Save, Stop and the like -- and on every dialog's
  OK, Cancel and Close, to find them at a glance. The words stay. *Tools > Settings > Show
  icons* turns them off. They are Microsoft's Fluent UI System Icons (MIT), shipped with
  pyflashgui and drawn in the theme's text colour.
- **Clear** on the right-click of the Python Console's output, as the Event Log has.
- **Report a bug...** in *Help > Diagnostics*: opens GitHub's bug form in the browser.

### Changed

- *Help > Diagnostics...* no longer copies the report to the clipboard as it opens: **Copy**
  does, when it is pressed.

## [0.2.2] - 2026-11-08

### Added

- **The Qt style in use** is shown greyed out at the bottom of *Tools > Settings > Theme*
  and in its tooltip, and *Help > Diagnostics* gives it with the theme -- and, for *Match
  the system*, whether the system gave light or dark.
- **Time on Event Log lines**, under *Tools > Settings*: the time of day in front of each
  line, to the second, kept when it is copied. Off to begin with, and kept with this
  computer rather than the workspace, as the theme is.
- An accessibility statement, `ACCESSIBILITY.md`, and a form for reporting a barrier.

### Changed

- The privacy policy in `CODE_SIGNING.md`, and `SECURITY.md`, name fetching the list of
  device packs and installing a pack as the third thing pyflashgui goes online for, and a
  CMSIS-Pack among the files that are data.
- *Tools > pyOCD device packs*: fetching the list says *Processing what was downloaded* once
  every file has arrived, for the half minute or so that takes, in place of a count that
  had reached its end.

### Fixed

- *View > Reset layout* left the Files pane or the Event Log floating, if it had been
  undocked, rather than putting it back in the window.

## [0.2.1] - 2026-10-25

### Added

- An error pyOCD or pylink reports in its own log -- a flash routine that ended in a fault,
  a probe that did not answer on disconnecting -- is put in the Event Log, named after the
  library. Their other lines, from information up, are kept for *Help > Diagnostics*.

### Changed

- pyOCD 0.46 or newer is needed. With it, what a pack's device reads as once erased comes
  from its flash routine -- `00` for an XMC4500 -- for *as the target says* in Crop, and
  for the rest of a page a file only partly fills.
- *Tools > pyOCD device packs*: the dialog, the tooltips and the question before a pack is
  downloaded say that a download cannot be stopped once it has started.
- *Help > Diagnostics...* opens in a window of its own, with Refresh, Copy and Save, and is
  no longer written to the Event Log. It says how the connection was made -- through pyOCD,
  the options pyOCD was given and what it made of the target -- the probes found, the memory
  map, the files, the last twenty operations in order with how each ended, what pyOCD and
  pylink said, recent warnings and errors, J-Link Commander's location, pyOCD's packs, the
  workspace and confirmations, and running threads.

## [0.2.0] - 2026-10-17

### Added

- *View > Python Console*: a Python prompt and *Run script...*, with `flash` to connect,
  read, write RAM, erase, program, verify and reset, each call waiting for its answer.
- *File > Run script...* and *File > Recent scripts*, the last five run in the workspace.
- *Tools > pyOCD device packs...*: find a device that is not in the list of targets, and
  install the CMSIS-Pack that describes it, for use through pyOCD, or add a `.pack` file
  downloaded by hand for a computer with no internet. Every device is listed, narrowed as a
  name is typed, with the address its pack is downloaded from. An installed copy of
  pyflashgui had no way to add one.
- *File > Workspace*: a new workspace, the one in use saved under another name, switching
  between them, and renaming and deleting them.
- *Tools > Settings > Add shortcut to desktop* on Windows; both shortcuts for a pip
  installation too.
- **Crop...** in a Memory pane makes a shorter copy of what is shown, named after it
  (*Read 1 cropped*): all of it but the erased bytes at the end, or a range. What erased
  flash reads as is chosen there -- as the target says, `FF` or `00` -- and kept for each
  target: an XMC4500's reads `00`. It takes the place of the tick beside Save, which made
  Save save less than was shown.
- A right click on a Memory pane's tab: **Close**, **Close the other Memory panes** and
  **Close all Memory panes**.
- **Stop when connecting** beside **Connect**, through pyOCD: untick it to attach to the
  target as it is, running, rather than stopping it. `flash.connect(stop=False)` in the
  console.
- **Program without erasing**, under the arrow beside **Program and verify**, writes to
  flash that **Erase...** has cleared already, so that it is not erased twice. Through
  pyOCD, and `flash.program(..., erase=False)` in the console. The rest of a page a file
  only partly covers is read and written back as it is. The tooltips of **Program and
  verify** and **Program** say that they erase the sectors they write to.

### Changed

- A Memory pane has no **Read...** of its own: reading is the Files pane's.
- The name offered for saving a read is where it starts and how long it is, as eight
  hexadecimal digits each, in place of the date and time.
- Beside the progress bar, what is being done -- *Erasing...*, *Programming...*,
  *Verifying...* -- even where there is no figure for how far along it is, and each stage
  starts the bar afresh rather than leaving the last one's 100%. Programming through
  J-Link Commander says in the Event Log how long J-Link took to erase, and to program and
  check, or that the flash held the image already. Reading and verifying say how long
  they took, as erasing and programming do.
- The Python Console takes several lines at once: Shift+Enter for another, or several
  pasted, and Enter runs them together.
- **Reset** has the ways a target can be restarted under an arrow: the usual way, by
  the reset pin, by software, or the processor only. The one chosen is remembered for
  the target. An XMC4500 reset the usual way through pyOCD stayed stopped, and starts
  by its reset pin. A target whose debug connection goes with the reset, as an XMC4500's
  does by its reset pin, is connected to again, leaving it running, and the Event Log
  says so.
- Changing **Using** no longer keeps the target chosen for the last backend, which names
  targets its own way: each backend remembers its own, chosen again on switching back.
- **Compare** marks the other entry too when it is open in a Memory pane, and the Event Log
  says *Comparison result for* the one against the other.
- **Through** in the bar across the top is **Using**.
- A file in RAM is said to go to RAM, not flash, and to stay on the device until it is
  next reset: it read as though the file itself would be lost.
- The speed box's first choice is **Default**, with what that comes to: 1 MHz through pyOCD,
  and auto through J-Link Commander. The Event Log says the speed on connecting.
- **Refresh** beside the probe is **Find probes**, and opening the list of probes looks
  again by itself when none was found. While it looks, the button says **Looking...**.
- The launchers notice a `.venv` whose Python has been uninstalled or replaced, and offer
  to make it again. On Windows, `.venv` is made from Python 3.14, 3.13 or 3.12 through
  the `py` launcher when one is installed, since every library has a ready-made download
  for them; a setup that fails no longer leaves a half-made `.venv` behind.
- The place for the Memory panes is kept beside the Files pane while none is open, saying
  how to fill it, rather than the Files pane taking the whole width. The pane arrangement
  saved by an earlier version is replaced by the default once.
- *Open workspace folder* is *File > Workspace > Open folder*, with the rest of what is
  done with a workspace.
- **Program and verify** is one button, with **Program** and **Verify** each on its own
  under its arrow, in place of the Verify button and the Verify and Reset ticks.
  Programming leaves the target stopped, however it was done: **Reset** starts it.
- The launchers no longer ask about a Start menu entry: the first start says in the Event
  Log where a shortcut is made.

### Removed

- The **Erase everything first** tick. **Erase...** erases all of the flash.

### Fixed

- A connect through pyOCD that failed left the probe held, so every later one failed too
  until the backend was switched and back.
- Through pyOCD, a J-Link is now told the device's core, from its pack, so it reads and
  writes a block at a time: a megabyte in seconds rather than minutes. For a target with
  no pack the Event Log says reading and writing go a word at a time, and that J-Link
  Commander is quicker for it.
- With pyOCD's *cortex_m* chosen, which knows only the address map every Cortex-M has,
  a file for the device's flash was said to be in RAM. Programming is now refused with
  why, and to choose the device itself; reading and comparing still work.
- Programming through pyOCD ran the bar through **Programming** twice: the first time is
  pyOCD erasing the sectors it is about to write, and is now shown as **Erasing**.
- With the board's power turned off while connected through pyOCD, the probe could not be
  connected to again (*No emulator with serial number*) though Find probes found it:
  pyflashgui now lets go of the probe even when disconnecting from the target fails.
- A pack's device chosen as pyOCD spells it -- *xmc4500_f100x1024* for the pack's
  *xmc4500-f100x1024* -- was not known to be in the pack, so its core was not found. Both
  spellings are one device, listed once.
- Erasing or programming through pyOCD a target attached to as it ran -- an XMC4500 with
  its firmware going -- could end in a HardFault (*IPSR=3*): the flash routine ran where
  the firmware had been stopped. The target is now reset and stopped first.
- Closing pyflashgui while connected could leave it waiting to let go of the probe, after
  a reset by the reset pin. Letting go is now given five seconds, on a thread of its own.
- Closing pyflashgui while it is working on the target, or while a script runs, says why
  it stays open in a box as well as in the Event Log.
- In the dark on Windows 10, an unticked box in a list (the Files pane, Erase) could hardly
  be seen; it now has an outline.
- In the Windows 11 style, a cell being edited (a binary's address in the Files pane) no
  longer shows its old value under the new one.

## [0.1.0] - 2026-10-11

### Added

- **Probe and target** in a bar across the top: the probe by its serial number, the
  target by name, the debug clock, and Connect. A simulated probe and target for trying
  pyflashgui with no hardware.
- **J-Link Commander** as a second way to a probe: a J-Link, through SEGGER's own
  software, for the devices beyond Cortex-M that it supports. SEGGER's software is not
  included.
- **Files**: a list of what is open -- ELF, Intel HEX, S-record and raw binary files, read
  again at each use and whenever one changes on disc, and what has been read from a
  target -- with a map underneath of where the ticked ones land, and Program, Verify,
  Erase, Reset and Read. A read can be ticked and written like a file, and any two
  entries can be compared.
- **Memory**: the bytes of each file and each read, as addresses, bytes and text, in a
  pane of its own that can be docked and tabbed, with a search for
  bytes or text and a way to an address. A read is saved from there as a raw binary,
  Intel HEX or S-record file, and is asked about before it is let go of unsaved.
  Through J-Link Commander, a read can leave out SEGGER's own setting up of the device, for
  a part where that changes its RAM.
- **A notice at the start**, each time, saying what programming a device can do and
  what to check first. The libraries load behind it.
- **Erase...**: all of a target's flash, some of its regions, or a range of addresses.
- **What the chosen target is**, at the foot of the window: its maker, its core where known,
  and how much flash and RAM it has.
- **Memory Map**: where the ticked files land on the chosen target, how full each flash
  region is, and what is wrong, worked out before anything is sent.
- The application's frame: the main window with dockable panes and the Event Log, workspaces,
  light and dark themes, the manual, and the Help menu with diagnostics, licences and a check
  for updates.
- Launchers for a source folder on Windows and Linux, and the build of the Windows installer.

[Unreleased]: https://github.com/davhodg/pyflashgui/compare/v0.2.7...HEAD
[0.2.7]: https://github.com/davhodg/pyflashgui/compare/v0.2.6...v0.2.7
[0.2.6]: https://github.com/davhodg/pyflashgui/compare/v0.2.5...v0.2.6
[0.2.5]: https://github.com/davhodg/pyflashgui/compare/v0.2.4...v0.2.5
[0.2.4]: https://github.com/davhodg/pyflashgui/compare/v0.2.3...v0.2.4
[0.2.3]: https://github.com/davhodg/pyflashgui/compare/v0.2.2...v0.2.3
[0.2.2]: https://github.com/davhodg/pyflashgui/compare/v0.2.1...v0.2.2
[0.2.1]: https://github.com/davhodg/pyflashgui/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/davhodg/pyflashgui/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/davhodg/pyflashgui/releases/tag/v0.1.0
