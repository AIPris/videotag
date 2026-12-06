"""Pure scoring: turn per-frame face embeddings into a per-person decision."""
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

TOP_K = 3
DEFAULT_MATCH = 0.363  # OpenCV's documented SFace cosine threshold; per-person values are calibrated
DEFAULT_MIN_FRAMES = 2
MAX_MATCH = 1.0  # similarities of normalised faces never exceed this: a higher threshold would match nobody


def valid_threshold(value: float) -> bool:
    """Whether a threshold set by hand means something: from OpenCV's documented value (also the floor of the calibrated
    ones) up to 1. NaN fails both comparisons."""
    return DEFAULT_MATCH <= value <= MAX_MATCH


def threshold_range() -> str:
    return f"from {DEFAULT_MATCH} to {MAX_MATCH:g}"


class Decision(StrEnum):
    AUTO = "auto"      # enough frames match and the references are solid: safe to tag
    REVIEW = "review"  # some frames match, or the references are thin: a human should confirm
    NONE = "none"


@dataclass(frozen=True)
class PersonModel:
    person_id: int
    name: str
    references: np.ndarray  # one L2-normalised embedding per row
    threshold: float
    can_auto: bool = True   # False while the references are too thin to trust a confident tag


@dataclass(frozen=True)
class PersonMatch:
    person_id: int
    name: str
    best: float | None  # highest per-frame similarity, None if no face was seen at all
    hit_frames: int
    decision: Decision


def face_similarity(face: np.ndarray, references: np.ndarray) -> float:
    """Mean of the top-k cosine similarities to the reference faces (all L2-normalised)."""
    return float(np.sort(references @ face)[-TOP_K:].mean())


def decide(hit_frames: int, min_frames: int, can_auto: bool) -> Decision:
    if hit_frames >= min_frames and can_auto:
        return Decision.AUTO
    return Decision.REVIEW if hit_frames else Decision.NONE


@dataclass(frozen=True)
class Sighting:
    frame_index: int
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 as fractions of the frame
    similarity: float


def claim(embedding: np.ndarray, models: list[PersonModel]) -> tuple[int | None, list[float]]:
    """Which person a face counts for: the one it resembles most, if that reaches their threshold (else None).
    Also the similarity to every person, in the order of `models`. Without any person nobody can claim it."""
    if not models:
        return None, []
    similarities = [face_similarity(embedding, model.references) for model in models]
    winner = int(np.argmax(similarities))
    return (winner if similarities[winner] >= models[winner].threshold else None), similarities


EVIDENCE_COUNT = 3  # how many faces of a person are kept to show why a video matched


def hit_sightings(frame_faces: list[list], models: list[PersonModel], index: int,
                  count: int = EVIDENCE_COUNT) -> list[Sighting]:
    """The faces that made `models[index]` a hit, best first, at most one per frame and `count` in all.

    Only a face the person won counts, as in `match_video`: the most similar face in a video can belong to somebody
    else (a sibling), and that would be misleading evidence."""
    best_in_frame = []
    for frame, faces in enumerate(frame_faces):
        hits = [Sighting(frame, face.box, face_similarity(face.embedding, models[index].references)) for face in faces
                if claim(face.embedding, models)[0] == index]
        if hits:
            best_in_frame.append(max(hits, key=lambda sighting: sighting.similarity))
    return sorted(best_in_frame, key=lambda sighting: -sighting.similarity)[:count]


def best_hit(frame_faces: list[list], models: list[PersonModel], index: int) -> Sighting | None:
    """Where `models[index]` is seen best among the faces they won (see `hit_sightings`), or None if they won none."""
    found = hit_sightings(frame_faces, models, index, count=1)
    return found[0] if found else None


def match_video(frame_faces: list[list], models: list[PersonModel],
                min_frames: int = DEFAULT_MIN_FRAMES) -> list[PersonMatch]:
    """Score one video against every known person.

    `frame_faces` holds the faces of each sampled frame (anything with an `.embedding`). A face only counts
    for the one person it resembles most, and only if that similarity reaches the person's threshold; a
    frame is a hit for a person when any of its faces counts for them. `best` is the highest similarity to
    the person over all faces, whoever the face was claimed by.
    """
    best: list[float | None] = [None] * len(models)
    hits = [0] * len(models)
    for faces in frame_faces:
        frame_hits = set()
        for face in faces:
            winner, similarities = claim(face.embedding, models)
            for index, similarity in enumerate(similarities):
                best[index] = similarity if best[index] is None else max(best[index], similarity)
            if winner is not None:
                frame_hits.add(winner)
        for index in frame_hits:
            hits[index] += 1
    return [PersonMatch(model.person_id, model.name, best[index], hits[index],
                        decide(hits[index], min_frames, model.can_auto))
            for index, model in enumerate(models)]
