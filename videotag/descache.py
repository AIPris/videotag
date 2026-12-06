"""Per-video descriptions kept on disk, so a video is only described again when it or the prompt/model changed.

An unusable answer is cached as "tried, nothing": describing is deterministic, so trying again would only repeat it.
"""
import json

from .config import STATE_DIR
from .describe import MODEL_ID, PROMPT_VERSION, Description
from .storage import DAMAGED, write_text_atomically

DESCRIBE_DIR = STATE_DIR / "describe"


def cache_key(video: dict) -> str:
    return f"{PROMPT_VERSION}|{MODEL_ID}|{video['filesize']}|{video['time']}"


def load(video_id: int, key: str) -> tuple[bool, Description | None]:
    """(found, description). `found` is False when the video has to be described: nothing saved, an entry for another
    file or prompt, or one that cannot be read (describing replaces it)."""
    path = DESCRIBE_DIR / f"{video_id}.json"
    if not path.exists():
        return False, None
    try:
        entry = json.loads(path.read_text(encoding="utf-8"))
        if entry["key"] != key:
            return False, None
        return True, Description.from_dict(entry["description"]) if entry["description"] else None
    except (OSError, *DAMAGED):
        return False, None


def save(video_id: int, key: str, description: Description | None) -> None:
    entry = {"key": key, "description": description.to_dict() if description else None}
    write_text_atomically(DESCRIBE_DIR / f"{video_id}.json", json.dumps(entry, ensure_ascii=False, indent=2))
