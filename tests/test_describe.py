import json
from pathlib import Path

import pytest

from videotag.describe import Description, evenly, evenly_in_time, parse_description


def answer(**overrides) -> str:
    data = {
        "summary": {"en": "A black cat explores a Christmas tree.", "de": "Eine schwarze Katze erkundet einen Weihnachtsbaum."},
        "topics": {"en": ["christmas", "cat"], "de": ["Weihnachten", "Katze"]},
        "objects": {"en": ["cat", "christmas tree"], "de": ["Katze", "Weihnachtsbaum"]},
        "place": None,
    }
    data.update(overrides)
    return json.dumps(data)


def test_a_complete_answer_is_parsed():
    description = parse_description(answer())
    assert description.summary_de == "Eine schwarze Katze erkundet einen Weihnachtsbaum."
    assert description.topics_en == ("christmas", "cat") and description.objects_de == ("Katze", "Weihnachtsbaum")
    assert description.place is None


def test_text_around_the_json_is_ignored():
    assert parse_description("Sure! Here you go:\n```json\n" + answer() + "\n```") is not None


@pytest.mark.parametrize("text", ["not json at all", "[]", "{}", '{"summary": "just a string"}',
                                  json.dumps({"summary": {"en": "only english"}})])
def test_unusable_answers_give_nothing(text):
    assert parse_description(text) is None


def test_a_place_needs_a_name_and_visible_evidence():
    kept = parse_description(answer(place={"name": "Tokyo", "evidence": "Warner Bros. Studio Tour Tokyo logo"}))
    assert (kept.place, kept.place_evidence) == ("Tokyo", "Warner Bros. Studio Tour Tokyo logo")


@pytest.mark.parametrize("place", [
    {"name": "Paris", "evidence": "no recognizable landmarks"},   # the model rating the absence of evidence
    {"name": "Paris", "evidence": ""},
    {"name": "null", "evidence": "a sign"},
    {"name": None, "evidence": "a sign"},
    "Paris",
])
def test_a_place_without_real_evidence_is_dropped(place):
    assert parse_description(answer(place=place)).place is None


def test_lists_are_cleaned_deduplicated_and_limited():
    many = [f"object {i}" for i in range(20)]
    description = parse_description(answer(objects={"en": ["cat", " cat ", "", 5, *many], "de": ["Katze"]}))
    assert description.objects_en[0] == "cat" and description.objects_en.count("cat") == 1
    assert len(description.objects_en) == 8


def test_a_description_survives_the_cache_round_trip():
    description = parse_description(answer(place={"name": "Tokyo", "evidence": "a logo"}))
    assert Description.from_dict(json.loads(json.dumps(description.to_dict()))) == description


def test_evenly_spreads_frames_over_the_whole_video():
    frames = [Path(f"f{i}.jpg") for i in range(11)]
    assert evenly(frames, 3) == [frames[0], frames[5], frames[10]]
    assert evenly(frames[:2], 6) == frames[:2]


def test_evenly_in_time_picks_the_frames_nearest_to_evenly_spaced_moments_however_the_frames_are_spaced():
    frames = [Path(f"f{number}.jpg") for number in range(7)]
    times = [0.0, 1.0, 2.0, 3.0, 4.0, 40.0, 100.0]  # dense at the start, sparse after
    assert evenly_in_time(frames, times, 3) == [frames[0], frames[5], frames[6]]
    assert evenly(frames, 3) == [frames[0], frames[3], frames[6]]  # by position it would look at the dense part


def test_evenly_in_time_never_hands_over_the_same_frame_twice_and_returns_a_short_clip_whole():
    frames = [Path(f"f{number}.jpg") for number in range(7)]
    assert evenly_in_time(frames, [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 100.0], 6) == [frames[0], frames[5], frames[6]]
    assert evenly_in_time(frames[:2], [0.0, 1.0], 6) == frames[:2]


# -- a model that cannot be loaded -------------------------------------------------------------------------------------

def test_a_model_that_cannot_be_loaded_is_tried_once_and_then_reported_as_unavailable(monkeypatch):
    from videotag import describe
    attempts = []

    def load(self):
        attempts.append(1)
        raise OSError("CUDA driver not found")

    monkeypatch.setattr(describe.Describer, "_load", load)
    describer = describe.Describer()
    for _ in range(3):
        with pytest.raises(describe.ModelUnavailable, match="OSError: CUDA driver not found"):
            describer.describe([])
    assert attempts == [1] and describer.unavailable == "OSError: CUDA driver not found"


def test_the_oldest_tested_transformers_is_the_bound_the_package_declares():
    import tomllib

    from videotag.describe import MIN_TRANSFORMERS
    project = tomllib.loads((Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert f"transformers>={MIN_TRANSFORMERS}" in project["optional-dependencies"]["describe"]
