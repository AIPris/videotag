"""The two face model files: pinned, checked by SHA-256, written in one step. The network is faked."""
import hashlib
import re
from types import SimpleNamespace

import pytest

from videotag import admin, face_models

WEIGHTS = b"the pinned weights"


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def model(tmp_path, monkeypatch):
    """One model the tool needs, whose pinned file holds WEIGHTS; and a fake GitHub that serves `served["bytes"]`."""
    path = tmp_path / "models" / "detector.onnx"
    monkeypatch.setattr(face_models, "MODEL_SOURCES", {path: ("face_detection_yunet", sha256(WEIGHTS))})
    served = {"bytes": WEIGHTS, "urls": []}

    def get(url, timeout):
        served["urls"].append(url)
        return SimpleNamespace(content=served["bytes"], raise_for_status=lambda: None)

    monkeypatch.setattr(face_models.requests, "get", get)
    return SimpleNamespace(path=path, served=served)


def test_a_missing_model_is_downloaded_from_a_pinned_commit_and_kept_once_it_matches(model):
    face_models.ensure_models()
    assert model.path.read_bytes() == WEIGHTS
    (url,) = model.served["urls"]
    assert re.search(r"/opencv/opencv_zoo/raw/[0-9a-f]{40}/models/face_detection_yunet/detector\.onnx$", url)


def test_a_download_that_is_not_the_pinned_file_is_refused_and_not_kept(model):
    model.served["bytes"] = b"something else"
    with pytest.raises(RuntimeError, match="detector.onnx is not the expected file"):
        face_models.ensure_models()
    assert not any(model.path.parent.glob("*"))  # neither the model nor a half-written copy


def test_a_model_that_is_in_place_and_matches_is_not_downloaded_again(model):
    model.path.parent.mkdir()
    model.path.write_bytes(WEIGHTS)
    face_models.ensure_models()
    assert model.served["urls"] == []


def test_a_cut_off_or_changed_model_is_downloaded_again(model, caplog):
    """A copy cut off by an interrupted download (written in place, before) looks complete by its name alone."""
    model.path.parent.mkdir()
    model.path.write_bytes(WEIGHTS[:5])
    with caplog.at_level("WARNING", logger="videotag"):
        face_models.ensure_models()
    assert model.path.read_bytes() == WEIGHTS and "not the expected file" in caplog.text


def test_the_pins_are_full_sha256_hashes_of_the_two_models_the_tool_loads():
    from videotag import faces
    assert set(face_models.MODEL_SOURCES) == {faces.DETECTOR_MODEL, faces.RECOGNIZER_MODEL}
    assert all(re.fullmatch(r"[0-9a-f]{64}", pin) for _, pin in face_models.MODEL_SOURCES.values())
    assert re.fullmatch(r"[0-9a-f]{40}", face_models.MODEL_COMMIT)


def test_doctor_says_which_models_are_missing_or_not_the_expected_file(model):
    check = admin._check_face_models()
    assert check.status == "warn" and "detector.onnx (missing)" in check.detail
    model.path.parent.mkdir()
    model.path.write_bytes(b"cut off")
    check = admin._check_face_models()
    assert check.status == "warn" and "detector.onnx (not the expected file)" in check.detail
    model.path.write_bytes(WEIGHTS)
    check = admin._check_face_models()
    assert check.status == "ok" and "checked" in check.detail
