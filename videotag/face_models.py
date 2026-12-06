"""The two face model files OpenCV loads: where they come from, and that they are exactly those files.

They are downloaded once from a pinned commit of OpenCV's model zoo and kept only when their SHA-256 matches the hash
pinned here, which is the git-LFS object id of the file at that commit. A copy that is missing or does not match (cut
off by an interrupted download, or changed) is downloaded again. This module does not import OpenCV, so `doctor` can
check the files quickly.
"""
import hashlib
import logging
from pathlib import Path

import requests

from .config import MODELS_DIR
from .storage import write_atomically

DETECTOR_MODEL = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
RECOGNIZER_MODEL = MODELS_DIR / "face_recognition_sface_2021dec.onnx"
MODEL_COMMIT = "48b10fa505aeb51fbd127fc60a5c660040e823b7"  # opencv/opencv_zoo, 2026-10-20; both files unchanged since 2023
MODEL_URL = "https://github.com/opencv/opencv_zoo/raw/{commit}/models/{folder}/{name}"
MODEL_SOURCES = {  # file -> (its folder in opencv_zoo/models, its SHA-256)
    DETECTOR_MODEL: ("face_detection_yunet", "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"),
    RECOGNIZER_MODEL: ("face_recognition_sface", "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79"),
}

log = logging.getLogger("videotag")


def _matches(data: bytes, pin: str) -> bool:
    return hashlib.sha256(data).hexdigest() == pin


def problems() -> dict[Path, str]:
    """The models that cannot be used as they are, and why."""
    found = {}
    for path, (_, pin) in MODEL_SOURCES.items():
        if not path.exists():
            found[path] = "missing"
        elif not _matches(path.read_bytes(), pin):
            found[path] = "not the expected file"
    return found


def ensure_models() -> None:
    """Every model in place and exactly the pinned file. A download is only kept when it matches."""
    for path, problem in problems().items():
        if problem != "missing":
            log.warning("the face model %s is %s, downloading it again", path.name, problem)
        folder, pin = MODEL_SOURCES[path]
        response = requests.get(MODEL_URL.format(commit=MODEL_COMMIT, folder=folder, name=path.name), timeout=120)
        response.raise_for_status()
        if not _matches(response.content, pin):
            raise RuntimeError(f"the downloaded face model {path.name} is not the expected file (its SHA-256 differs from "
                               "the pinned one), so it was not kept")
        write_atomically(path, lambda out, data=response.content: out.write(data))
