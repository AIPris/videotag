"""The frames of a library video: downloaded to a temporary folder, cut (ffmpeg is stubbed here), cleaned up."""
import cv2
import numpy as np
import pytest

from videotag import scanner
from videotag.matcher import Sighting
from videotag.sampling import PRESETS

VIDEO = {"id": 12, "filename": "Clip.MOV", "filesize": 10, "time": 1}
THOROUGH = PRESETS["thorough"]


class DownloadingClient:
    def __init__(self):
        self.downloaded = []

    def download(self, item_id, dest):
        dest.write_bytes(b"video bytes")
        self.downloaded.append(dest)
        return dest


@pytest.fixture
def cut(monkeypatch):
    """ffmpeg, stubbed: three grey frames, frame n of brightness n*50."""
    calls = []

    def sample_frames(video, out_dir, sampling):
        calls.append((video, sampling))
        paths = []
        for number in range(1, 4):
            path = out_dir / f"f{number:04d}.jpg"
            path.write_bytes(cv2.imencode(".jpg", np.full((40, 40, 3), number * 50, np.uint8))[1].tobytes())
            paths.append(path)
        return paths

    monkeypatch.setattr(scanner, "sample_frames", sample_frames)
    return calls


def test_the_frames_of_a_video_come_from_one_download_that_is_removed_afterwards(cut):
    client = DownloadingClient()
    with scanner.video_frames(client, VIDEO, THOROUGH) as frames:
        assert [frame.name for frame in frames] == ["f0001.jpg", "f0002.jpg", "f0003.jpg"]
        assert all(frame.exists() for frame in frames) and client.downloaded[0].suffix == ".mov"
    assert cut == [(client.downloaded[0], THOROUGH)]
    assert not client.downloaded[0].parent.exists() and not any(frame.exists() for frame in frames)


def test_the_download_is_removed_even_when_using_the_frames_fails(cut):
    client = DownloadingClient()
    with pytest.raises(RuntimeError), scanner.video_frames(client, VIDEO, THOROUGH):
        raise RuntimeError("the crop broke")
    assert not client.downloaded[0].parent.exists()


def test_a_crop_is_cut_from_the_frame_the_sighting_names(cut):
    crop = scanner.frame_crop(DownloadingClient(), VIDEO, THOROUGH, Sighting(1, (0.25, 0.25, 0.75, 0.75), 0.9))
    assert round(cv2.imdecode(np.frombuffer(crop, np.uint8), cv2.IMREAD_COLOR).mean() / 50) == 2  # frame index 1 is f0002


def test_a_crop_of_a_frame_the_video_does_not_have_fails_clearly(cut):
    with pytest.raises(ValueError, match="frame 7 .* 3 frames"):
        scanner.frame_crop(DownloadingClient(), VIDEO, THOROUGH, Sighting(7, (0.25, 0.25, 0.75, 0.75), 0.9))


def test_the_faces_of_a_local_video_are_found_frame_by_frame_and_the_frames_are_removed(cut, tmp_path):
    seen = []

    class Engine:
        def faces(self, frame):
            seen.append(frame)
            return [frame.name]

    assert scanner.frame_faces_of(Engine(), tmp_path / "control.mp4", THOROUGH) == [["f0001.jpg"], ["f0002.jpg"], ["f0003.jpg"]]
    assert not any(frame.exists() for frame in seen)
