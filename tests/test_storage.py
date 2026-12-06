import contextlib
import io
import os
import threading
import time
from unittest import mock

import numpy as np
import pytest

from videotag import descache, facecache, refcache
from videotag.describe import Description
from videotag.lock import AlreadyRunning, single_run, taken_at
from videotag.sampling import PRESETS
from videotag.state import State, StateError, WrittenTag


def test_state_survives_a_restart(tmp_path):
    path = tmp_path / "state.json"
    state = State(path, [WrittenTag(1, 2, 3, "Alice?", "review", "2026-01-01")], {(4, 2)}, {(5, 2)}, 77, {(8, 2): 900},
                  {9: "[videotag]\nEN: x\n[/videotag]"}, {10})
    state.save()
    loaded = State.load(path)
    assert loaded.written == state.written and loaded.rejected == {(4, 2)} and loaded.confirmed == {(5, 2)}
    assert loaded.review_album == 77 and loaded.faces == {(8, 2): 900}
    assert loaded.descriptions == {9: "[videotag]\nEN: x\n[/videotag]"} and loaded.description_rejected == {10}


def test_a_state_file_from_before_albums_and_faces_existed_still_loads(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"written": [], "rejected": [], "confirmed": []}', encoding="utf-8")
    loaded = State.load(path)
    assert loaded.review_album is None and loaded.faces == {} and loaded.descriptions == {}
    assert loaded.description_rejected == set()


def test_the_albums_of_the_one_album_per_person_era_are_forgotten(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"written": [], "rejected": [], "confirmed": [], "albums": {"2": 77, "3": 78}}', encoding="utf-8")
    loaded = State.load(path)
    assert loaded.review_album is None
    loaded.save()
    assert "albums" not in path.read_text(encoding="utf-8")


def test_description_cache_round_trip_including_an_unusable_answer(tmp_path, monkeypatch):
    monkeypatch.setattr(descache, "DESCRIBE_DIR", tmp_path)
    description = Description("A cat.", "Eine Katze.", ("cat",), ("Katze",), ("cat",), ("Katze",), "Tokyo", "a logo")
    assert descache.load(1, "key") == (False, None)
    descache.save(1, "key", description)
    assert descache.load(1, "key") == (True, description)
    assert descache.load(1, "other-key") == (False, None)
    descache.save(2, "key", None)  # tried, nothing usable: not tried again
    assert descache.load(2, "key") == (True, None)


def test_a_missing_state_file_is_an_empty_state(tmp_path):
    assert State.load(tmp_path / "none.json").written == []


def test_a_state_file_saved_with_a_byte_order_mark_still_loads(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"written": [], "rejected": [[1, 2]], "confirmed": []}', encoding="utf-8-sig")
    assert State.load(path).rejected == {(1, 2)}


@pytest.mark.parametrize("content", ["not json", '{"written": []}', "[]"])
def test_an_unreadable_state_file_stops_the_run_instead_of_being_ignored(tmp_path, content):
    path = tmp_path / "state.json"
    path.write_text(content, encoding="utf-8")
    with pytest.raises(StateError):
        State.load(path)


def test_a_second_run_is_refused_while_the_first_holds_the_lock(tmp_path):
    lock = tmp_path / "run.lock"
    with single_run(lock), pytest.raises(AlreadyRunning), single_run(lock):
        pass
    with single_run(lock):  # released afterwards
        pass


def test_a_stale_lock_is_taken_over(tmp_path):
    lock = tmp_path / "run.lock"
    lock.write_text("")
    old = time.time() - 10_000
    os.utime(lock, (old, old))
    with single_run(lock, stale_after=3600):
        assert lock.exists()


def test_a_run_that_outlasts_the_stale_limit_keeps_its_lock(tmp_path):
    lock = tmp_path / "run.lock"
    with single_run(lock, stale_after=1.0, heartbeat=0.05):
        time.sleep(1.6)  # longer than the limit: only a refreshed lock is still held
        with pytest.raises(AlreadyRunning), single_run(lock, stale_after=1.0):
            pass
        assert time.time() - lock.stat().st_mtime < 1.0


def test_the_heartbeat_ends_with_the_run_and_does_not_bring_the_lock_back(tmp_path):
    lock = tmp_path / "run.lock"
    with single_run(lock, heartbeat=0.05):
        pass
    time.sleep(0.2)
    assert not lock.exists()
    assert not any(thread.name == "videotag-lock-heartbeat" for thread in threading.enumerate())


def test_the_lock_records_when_it_was_taken_even_after_it_was_refreshed(tmp_path):
    lock = tmp_path / "run.lock"
    before = time.time()
    with single_run(lock, heartbeat=0.05):
        time.sleep(0.3)
        assert before - 0.01 <= taken_at(lock) <= before + 0.2
        assert lock.stat().st_mtime > taken_at(lock) + 0.1


def test_a_lock_without_a_record_was_taken_when_it_was_last_written(tmp_path):
    lock = tmp_path / "run.lock"
    lock.write_text("")
    os.utime(lock, (1_000, 1_000))
    assert taken_at(lock) == 1_000
    assert taken_at(tmp_path / "missing.lock") is None


# -- damaged files and writes cut short ------------------------------------------------------------------------------

class Killed(BaseException):
    """The process dies here: nothing after this point runs (a BaseException, so no `except Exception` sees it)."""


class _DyingFile:
    """A file being written when the process is killed: its first bytes reach the disk, then nothing more."""

    def __init__(self, handle):
        self._handle = handle

    def write(self, data):
        self._handle.write(data[:8])
        self._handle.flush()
        raise Killed

    def __getattr__(self, name):
        return getattr(self._handle, name)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self._handle.close()


@contextlib.contextmanager
def killed_while_writing():
    """Whatever the code under test writes, the process is killed in the middle of it."""
    real_open, opened = io.open, []

    def dying_open(file, mode="r", *args, **kwargs):
        handle = real_open(file, mode, *args, **kwargs)
        if not any(flag in mode for flag in "wax"):
            return handle
        opened.append(handle)
        return _DyingFile(handle)

    try:
        with mock.patch("io.open", dying_open), pytest.raises(Killed):
            yield
    finally:
        for handle in opened:  # a dead process holds no file open
            handle.close()


@pytest.fixture
def stores(tmp_path, monkeypatch):
    monkeypatch.setattr(facecache, "FACES_DIR", tmp_path / "faces")
    monkeypatch.setattr(descache, "DESCRIBE_DIR", tmp_path / "describe")
    monkeypatch.setattr(refcache, "REFS_DIR", tmp_path / "reffaces")
    return tmp_path


CLIP = {"id": 7, "filesize": 10, "time": 1}
PHOTO = {"id": 11, "filesize": 10, "time": 1}
CAT = Description("A cat.", "Eine Katze.", ("cat",), ("Katze",), ("cat",), ("Katze",))
DAMAGE = {"empty": lambda data: b"", "truncated": lambda data: data[:len(data) // 2]}


def damage(path, how):
    path.write_bytes(DAMAGE[how](path.read_bytes()))


@pytest.mark.parametrize("how", DAMAGE)
def test_a_damaged_face_cache_entry_is_a_miss_for_the_run_and_the_dashboard_and_is_replaced(stores, how):
    facecache.save(7, CLIP, [[]], PRESETS["thorough"])
    damage(stores / "faces" / "7.npz", how)
    assert facecache.load(7, CLIP) is None and facecache.summaries() == []
    facecache.save(7, CLIP, [[], []], PRESETS["thorough"])  # analysed again
    assert facecache.load(7, CLIP).faces == [[], []]


@pytest.mark.parametrize("how", DAMAGE)
def test_a_damaged_description_cache_entry_is_a_miss(stores, how):
    descache.save(7, "key", CAT)
    damage(stores / "describe" / "7.json", how)
    assert descache.load(7, "key") == (False, None)


@pytest.mark.parametrize("how", DAMAGE)
def test_a_damaged_reference_face_entry_is_a_miss(stores, how):
    refcache.save(PHOTO, [np.ones(128, np.float32)])
    damage(stores / "reffaces" / "11.npz", how)
    assert refcache.load(PHOTO) is None


def test_a_face_cache_save_cut_short_leaves_the_previous_entry(stores):
    facecache.save(7, CLIP, [[]], PRESETS["thorough"])
    with killed_while_writing():
        facecache.save(7, CLIP, [[], [], []], PRESETS["thorough"])
    assert facecache.load(7, CLIP).faces == [[]]


def test_a_description_cache_save_cut_short_leaves_the_previous_entry(stores):
    descache.save(7, "key", CAT)
    with killed_while_writing():
        descache.save(7, "key", None)
    assert descache.load(7, "key") == (True, CAT)


def test_a_state_save_cut_short_leaves_the_previous_complete_state(tmp_path):
    state = State(tmp_path / "state.json", rejected={(1, 2)})
    state.save()
    state.rejected.add((3, 4))
    with killed_while_writing():
        state.save()
    assert State.load(tmp_path / "state.json").rejected == {(1, 2)}


def test_a_damaged_state_file_falls_back_to_the_copy_from_before_the_last_change(tmp_path, caplog):
    path = tmp_path / "state.json"
    state = State(path, rejected={(1, 2)})
    state.save()
    state.rejected.add((3, 4))
    state.save()
    path.write_text('{"written": [', encoding="utf-8")  # broken by an editor
    with caplog.at_level("WARNING", logger="videotag"):
        recovered = State.load(path)
    assert recovered.rejected == {(1, 2)} and recovered.path == path
    assert "state.json.bak" in caplog.text


def test_a_damaged_state_file_without_a_usable_copy_still_stops_the_run(tmp_path):
    path = tmp_path / "state.json"
    path.write_text('{"written": [', encoding="utf-8")
    with pytest.raises(StateError, match="unreadable"):
        State.load(path)
    (tmp_path / "state.json.bak").write_text("", encoding="utf-8")
    with pytest.raises(StateError, match="unreadable"):
        State.load(path)


def test_the_copy_is_always_a_complete_earlier_state_even_after_a_fallback(tmp_path):
    path = tmp_path / "state.json"
    state = State(path, rejected={(1, 2)})
    state.save()
    state.save()
    path.write_text("broken", encoding="utf-8")
    recovered = State.load(path)
    recovered.rejected.add((5, 6))
    recovered.save()  # the broken file is never kept as the copy
    assert State.load(tmp_path / "state.json.bak").rejected == {(1, 2)}
    assert State.load(path).rejected == {(1, 2), (5, 6)}


# -- a file another program holds open for a moment (Windows) ---------------------------------------------------------

def held_for(times, monkeypatch):
    """os.replace that fails like Windows does while another program (a dashboard read, antivirus, the search indexer)
    has the file open, `times` times, and then works."""
    from videotag import storage
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(target)
        if len(calls) <= times:
            raise PermissionError(13, "The process cannot access the file because it is being used by another process")
        real(source, target)

    monkeypatch.setattr(storage.os, "replace", replace)
    monkeypatch.setattr(storage, "REPLACE_WAITS", (0, 0, 0))
    return calls


def test_a_file_another_program_holds_for_a_moment_is_still_written(tmp_path, monkeypatch):
    from videotag.storage import write_text_atomically
    calls = held_for(2, monkeypatch)
    write_text_atomically(tmp_path / "settings.json", "new")
    assert (tmp_path / "settings.json").read_text(encoding="utf-8") == "new" and len(calls) == 3


def test_a_file_that_stays_held_is_an_error_after_a_few_tries(tmp_path, monkeypatch):
    from videotag.storage import write_text_atomically
    calls = held_for(99, monkeypatch)
    with pytest.raises(PermissionError):
        write_text_atomically(tmp_path / "settings.json", "new")
    assert len(calls) == 4
