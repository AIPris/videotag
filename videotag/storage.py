"""Writing the files the tool keeps so that no process that is killed (or a power cut) leaves one half written, and the
one rule for what reading a damaged file can raise.

A run lasts hours and is routinely stopped: a reboot, a scheduler's time limit, a kill. Every store goes through a
temporary file next to its final name, made durable and then put in place in one step, so whoever reads it next finds
the old content or the new one.
"""
import os
import time
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import BinaryIO

# What reading a damaged file raises: an empty one (EOFError from numpy), half a zip (BadZipFile), broken JSON or text
# (ValueError), a field that is gone or of another kind (KeyError, TypeError). A cache entry that does is simply a miss.
DAMAGED = (EOFError, zipfile.BadZipFile, ValueError, KeyError, TypeError)
# The waits before the final step is tried again. On Windows it fails with PermissionError while another program has
# the file open for a moment: the dashboard reading it, antivirus, the search indexer.
REPLACE_WAITS = (0.1, 0.5, 2.0)


def write_atomically(path: Path, write: Callable[[BinaryIO], object]) -> None:
    """Write `path` through `write(file)` on a temporary file, then replace `path` with it in one step."""
    path.parent.mkdir(parents=True, exist_ok=True)
    scratch = path.with_name(path.name + ".part")
    with scratch.open("wb") as out:
        write(out)
        out.flush()
        os.fsync(out.fileno())  # on disk before the rename: after a power cut the new name never holds an empty file
    for wait in REPLACE_WAITS:
        try:
            os.replace(scratch, path)
            return
        except PermissionError:
            time.sleep(wait)
    os.replace(scratch, path)


def write_text_atomically(path: Path, text: str) -> None:
    write_atomically(path, lambda out: out.write(text.encode("utf-8")))
