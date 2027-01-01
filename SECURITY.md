# Security policy

## Reporting a vulnerability

Please report it privately rather than in a public issue:
**[report a vulnerability](https://github.com/davhodg/pyflashgui/security/advisories/new)**,
which is also under the repository's *Security* tab.

Say what you found, how to make it happen, and which version or commit you
were running -- *Help > About pyflashgui* has a box to copy that from.

Every report is read and answered as soon as possible. The fix and the
advisory are published together, and you are credited in the advisory unless
you would rather not be.

## Versions that get fixes

The latest release and `master`. Older releases are not patched: upgrading
is the fix.

## What to report

A way for someone else to run code, read or write files, or go online through pyflashgui
without your say: from a file meant to be data (a firmware image, a workspace's settings, a
CMSIS-Pack or the list of packs, or a page of the manual), or from another user on the same
computer.

pyflashgui goes online only when asked: *Help > Check for updates*, fetching the list of packs or
installing one in *Tools > pyOCD device packs*, and opening a web page you chose. Anything else is
a fault to report.

Scripts run from *File > Run script...* and the Python Console are code, and run as code: that
is by design.
