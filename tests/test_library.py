"""The local cache of downloaded reference photos."""
import pytest

from videotag import library

PHOTO = {"id": 12, "filename": "IMG_0001.JPG", "filesize": 100, "time": 1700000000}


class DownloadingClient:
    def __init__(self):
        self.downloads = []

    def download(self, item_id, dest):
        self.downloads.append(item_id)
        dest.write_bytes(f"download {len(self.downloads)}".encode())
        return dest


@pytest.fixture(autouse=True)
def cache(tmp_path, monkeypatch):
    monkeypatch.setattr(library, "CACHE_DIR", tmp_path)
    return tmp_path / "photos"


def test_a_photo_is_downloaded_once_and_then_read_from_the_cache():
    client = DownloadingClient()
    assert library.fetch(client, PHOTO) == library.fetch(client, PHOTO)
    assert client.downloads == [12]


@pytest.mark.parametrize("change", [{"filesize": 101}, {"time": 1700000001}])
def test_a_photo_that_changed_in_photos_is_downloaded_again_and_the_old_copy_removed(cache, change):
    """Its saved faces are keyed by size and time (refcache), so they must be computed from the file Photos holds now."""
    client = DownloadingClient()
    library.fetch(client, PHOTO)
    current = library.fetch(client, {**PHOTO, **change})
    assert client.downloads == [12, 12] and current.read_bytes() == b"download 2"
    assert list(cache.iterdir()) == [current]


def test_a_copy_from_before_the_cache_knew_size_and_time_is_replaced(cache):
    cache.mkdir()
    (cache / "12.jpg").write_bytes(b"cached by id alone")
    client = DownloadingClient()
    assert library.fetch(client, PHOTO).read_bytes() == b"download 1"
    assert [path.name for path in cache.iterdir()] == [library.fetch(client, PHOTO).name]


def test_the_copies_of_other_photos_are_left_alone(cache):
    client = DownloadingClient()
    others = [library.fetch(client, {**PHOTO, "id": other}) for other in (1, 120, 3412)]
    library.fetch(client, PHOTO)
    library.fetch(client, {**PHOTO, "filesize": 101})
    assert all(path.exists() for path in others)
