"""What this tool remembers between runs: the tags it wrote and what the user did about them.

Each save first keeps the state as it was until then as `state.json.bak`, so a damaged state file (an editor broke it, a
disk fault) costs at most the last change instead of everything."""
import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import STATE_DIR
from .storage import DAMAGED, write_text_atomically

STATE_FILE = STATE_DIR / "state.json"
log = logging.getLogger("videotag")


def backup_of(path: Path) -> Path:
    return path.with_name(path.name + ".bak")


@dataclass(frozen=True)
class WrittenTag:
    item_id: int
    person_id: int
    tag_id: int
    tag_name: str
    level: str      # "auto" or "review"
    added_at: str


class StateError(RuntimeError):
    pass


@dataclass
class State:
    path: Path = STATE_FILE
    written: list[WrittenTag] = field(default_factory=list)       # tags this tool added and that are still there
    rejected: set[tuple[int, int]] = field(default_factory=set)   # (video, person): the user removed our tag
    confirmed: set[tuple[int, int]] = field(default_factory=set)  # (video, person): the user tagged it themselves
    review_album: int | None = None                               # id of the "to check" album this tool created
    faces: dict[tuple[int, int], int] = field(default_factory=dict)  # (video, person) -> id of the face record this tool created
    descriptions: dict[int, str] = field(default_factory=dict)    # video -> the description block this tool wrote
    description_rejected: set[int] = field(default_factory=set)   # videos whose block the user deleted
    _saved: str | None = field(default=None, repr=False, compare=False)  # the file as it is now: the next save's backup

    @classmethod
    def load(cls, path: Path = STATE_FILE) -> "State":
        """A missing file is an empty state. A damaged one is replaced by its backup, the state before the last change.
        If that cannot be read either, the run stops: guessing could re-add rejected tags."""
        if not path.exists():
            return cls(path)
        try:
            return cls._parse(path, path.read_text(encoding="utf-8-sig"))  # editors on Windows may add a BOM
        except DAMAGED as exc:
            damage = type(exc).__name__
        backup = backup_of(path)
        try:
            state = cls._parse(path, backup.read_text(encoding="utf-8-sig"))
        except (OSError, *DAMAGED):
            also = f", and so is its backup {backup.name}" if backup.exists() else ""
            raise StateError(f"state file {path} is unreadable ({damage}){also}; fix or delete it") from None
        log.warning("state file %s is unreadable (%s), using %s: the state before the last change", path, damage, backup.name)
        return state

    @classmethod
    def _parse(cls, path: Path, text: str) -> "State":
        raw = json.loads(text)
        return cls(path, [WrittenTag(**row) for row in raw["written"]],
                   {tuple(pair) for pair in raw["rejected"]}, {tuple(pair) for pair in raw["confirmed"]},
                   raw.get("review_album"),  # the per-person "albums" of older files are not read: the user's to clean up
                   {(row["item_id"], row["person_id"]): row["face_id"] for row in raw.get("faces", [])},
                   {int(video): block for video, block in raw.get("descriptions", {}).items()},
                   set(raw.get("description_rejected", [])), _saved=text)

    def save(self) -> None:
        """Write the state whole, never in place, after keeping the previous one as the backup. That one comes from
        memory, not from the file, so a damaged file is never kept as the backup."""
        text = json.dumps({
            "written": [asdict(tag) for tag in self.written],
            "rejected": sorted(self.rejected),
            "confirmed": sorted(self.confirmed),
            "review_album": self.review_album,
            "faces": [{"item_id": item, "person_id": person, "face_id": face}
                      for (item, person), face in sorted(self.faces.items())],
            "descriptions": {str(video): block for video, block in sorted(self.descriptions.items())},
            "description_rejected": sorted(self.description_rejected),
        }, indent=2)
        if self._saved is not None:
            write_text_atomically(backup_of(self.path), self._saved)
        write_text_atomically(self.path, text)
        self._saved = text
