"""Images and models are read whatever characters their paths hold (OpenCV cannot open non-ASCII paths on Windows)."""
import os
import shutil
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

from videotag import face_models, faces

# A folder holding the two face models, to test against the real ones (the tests never download them).
REAL_MODELS = os.environ.get("VIDEOTAG_TEST_MODELS")


def write_image(path, image):
    """cv2.imwrite cannot write to a non-ASCII path on Windows either."""
    ok, data = cv2.imencode(".png", image)
    assert ok
    path.write_bytes(data.tobytes())


@pytest.fixture
def unicode_folder(tmp_path):
    folder = tmp_path / "Fotos-äöü-ß"
    folder.mkdir()
    return folder


def frame_with_a_white_square():
    image = np.zeros((40, 60, 3), np.uint8)
    image[10:30, 15:45] = 255
    return image


def test_a_face_crop_is_cut_from_a_frame_in_a_folder_with_non_ascii_characters(unicode_folder):
    write_image(unicode_folder / "f0001.png", frame_with_a_white_square())
    crop = cv2.imdecode(np.frombuffer(faces.crop_jpeg(unicode_folder / "f0001.png", (0.25, 0.25, 0.75, 0.75)), np.uint8),
                        cv2.IMREAD_COLOR)
    assert crop.shape[0] < 40 and crop.shape[1] < 60  # a part of the frame ...
    assert crop[crop.shape[0] // 2, crop.shape[1] // 2].tolist() == [255, 255, 255]  # ... around the white square


def test_an_image_in_a_folder_with_non_ascii_characters_reaches_the_detector(unicode_folder):
    write_image(unicode_folder / "photo.png", frame_with_a_white_square())
    engine, seen = object.__new__(faces.FaceEngine), []
    engine._max_side = 1280
    engine._detector = SimpleNamespace(setInputSize=lambda size: None, detect=lambda image: seen.append(image.shape) or (0, None))
    assert engine.faces(unicode_folder / "photo.png") == [] and seen == [(40, 60, 3)]


def test_a_file_that_exists_but_cannot_be_decoded_is_a_warning_not_silently_no_faces(tmp_path, caplog):
    (tmp_path / "broken.jpg").write_bytes(b"not an image at all")
    engine = object.__new__(faces.FaceEngine)  # no detector needed: nothing gets that far
    with caplog.at_level("WARNING", logger="videotag"):
        assert engine.faces(tmp_path / "broken.jpg") == []
    assert "broken.jpg" in caplog.text and "could not be decoded" in caplog.text


def on_its_side(jpeg: bytes) -> bytes:
    """The JPEG with an EXIF orientation of 6: the camera was turned, the picture is shown turned 90 degrees clockwise."""
    entry = (0x0112).to_bytes(2, "little") + (3).to_bytes(2, "little") + (1).to_bytes(4, "little") + (6).to_bytes(4, "little")
    exif = b"Exif\x00\x00" + b"II*\x00" + (8).to_bytes(4, "little") + (1).to_bytes(2, "little") + entry + bytes(4)
    return jpeg[:2] + b"\xff\xe1" + (len(exif) + 2).to_bytes(2, "big") + exif + jpeg[2:]


def test_a_photo_taken_on_its_side_is_read_upright_as_photos_shows_it(unicode_folder):
    wide = cv2.imencode(".jpg", np.zeros((20, 40, 3), np.uint8))[1].tobytes()  # 40 wide, 20 high as stored
    (unicode_folder / "photo.jpg").write_bytes(on_its_side(wide))
    assert faces.read_image(unicode_folder / "photo.jpg").shape[:2] == (40, 20)


def test_a_frame_that_cannot_be_read_is_a_clear_error_for_its_crop(tmp_path):
    (tmp_path / "f0001.jpg").write_bytes(b"")
    with pytest.raises(ValueError, match="could not be decoded"):
        faces.crop_jpeg(tmp_path / "f0001.jpg", (0.25, 0.25, 0.75, 0.75))


def test_the_models_are_handed_to_opencv_as_bytes_read_by_python(unicode_folder, monkeypatch):
    (unicode_folder / "detector.onnx").write_bytes(b"detector weights")
    (unicode_folder / "recognizer.onnx").write_bytes(b"recognizer weights")
    monkeypatch.setattr(faces, "DETECTOR_MODEL", unicode_folder / "detector.onnx")
    monkeypatch.setattr(faces, "RECOGNIZER_MODEL", unicode_folder / "recognizer.onnx")
    monkeypatch.setattr(faces, "ensure_models", lambda: None)
    created = {}
    fake_cv2 = SimpleNamespace(
        FaceDetectorYN=SimpleNamespace(create=lambda *args: created.setdefault("detector", args)),
        FaceRecognizerSF=SimpleNamespace(create=lambda *args: created.setdefault("recognizer", args)))
    monkeypatch.setattr(faces, "cv2", fake_cv2)
    faces.FaceEngine()
    assert created["detector"][0] == "onnx" and created["detector"][1].tobytes() == b"detector weights"
    assert created["recognizer"][0] == "onnx" and created["recognizer"][1].tobytes() == b"recognizer weights"


@pytest.mark.skipif(not REAL_MODELS, reason="set VIDEOTAG_TEST_MODELS to a folder holding the two face models")
def test_the_real_models_load_and_run_from_a_folder_with_non_ascii_characters(unicode_folder, monkeypatch):
    for name in (faces.DETECTOR_MODEL.name, faces.RECOGNIZER_MODEL.name):
        shutil.copy(os.path.join(REAL_MODELS, name), unicode_folder / name)
    monkeypatch.setattr(faces, "DETECTOR_MODEL", unicode_folder / faces.DETECTOR_MODEL.name)
    monkeypatch.setattr(faces, "RECOGNIZER_MODEL", unicode_folder / faces.RECOGNIZER_MODEL.name)
    monkeypatch.setattr(face_models, "MODEL_SOURCES", {unicode_folder / path.name: source  # checked, never downloaded
                                                      for path, source in face_models.MODEL_SOURCES.items()})
    write_image(unicode_folder / "photo.png", frame_with_a_white_square())
    assert faces.FaceEngine().faces(unicode_folder / "photo.png") == []  # no face in it, and no error
