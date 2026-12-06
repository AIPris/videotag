"""Writing descriptions into Photos, where the item description is searchable.

The tool owns one marked block inside a video's description and leaves the user's own text around it alone:

    <the user's text>

    [vt]
    EN: <summary> | <topic and object keywords>
    DE: <Zusammenfassung> | <Schlagwörter>
    @ <place> (<evidence>)
    [/vt]

Search matches any part of the text, so the block carries no label words ("topics", "objects", "video" ...)
that every video would share: searching for those would return the whole library. The marker is short for the
same reason. Blocks written with the earlier marker `[videotag]` are still recognised, and get rewritten in the
current format, instead of looking as if the user had deleted them.

If the user deletes the block it counts as a rejection and is never written again; a block the user edited is
left alone. Undo removes only the block.
"""
import logging
import re
from dataclasses import dataclass

from .describe import Description
from .state import State
from .synology import PhotosClient, SynologyError

START, END = "[vt]", "[/vt]"
_BLOCK = re.compile(r"\[(?:vt|videotag)\].*?\[/(?:vt|videotag)\]", re.DOTALL)

log = logging.getLogger("videotag")


@dataclass(frozen=True)
class DescriptionAction:
    video_id: int
    block: str   # the part this tool owns; it is merged into the description as Photos holds it when it is written


def _sentence(text: str) -> str:
    return text if text[-1] in ".!?" else text + "."


def _line(prefix: str, summary: str, topics: tuple[str, ...], objects: tuple[str, ...]) -> str:
    unique: dict[str, str] = {}
    for word in (*topics, *objects):  # topics first, no repeats
        unique.setdefault(word.lower(), word)
    keywords = list(unique.values())
    line = f"{prefix} {_sentence(summary)}"
    return f"{line} | {', '.join(keywords)}" if keywords else line


def render_block(description: Description) -> str:
    lines = [START,
             _line("EN:", description.summary_en, description.topics_en, description.objects_en),
             _line("DE:", description.summary_de, description.topics_de, description.objects_de)]
    if description.place:
        lines.append(f"@ {description.place} ({description.place_evidence})")
    lines.append(END)
    return "\n".join(lines)


def extract_block(text: str) -> str | None:
    found = _BLOCK.search(text)
    return found.group(0) if found else None


def merge_block(text: str, block: str) -> str:
    """Replace our block in `text`, or append it after the user's own text."""
    if extract_block(text) is not None:
        return _BLOCK.sub(lambda _: block, text, count=1)
    return f"{text.rstrip()}\n\n{block}" if text.strip() else block


def strip_block(text: str) -> str:
    return _BLOCK.sub("", text, count=1).strip()


def _learn_deletion(state: State, video_id: int, text: str | None) -> bool:
    """A block this tool wrote that is gone from the video's description (`text`, None when unknown) was deleted by the
    user: a rejection. Returns whether it was."""
    if video_id in state.descriptions and text is not None and extract_block(text) is None:
        del state.descriptions[video_id]
        state.description_rejected.add(video_id)
        return True
    return False


def sync_description_feedback(state: State, videos: list[dict]) -> None:
    current = {video["id"]: video["additional"]["description"] for video in videos}
    for video_id in list(state.descriptions):
        _learn_deletion(state, video_id, current.get(video_id))


def _new_description(current: str, block: str, written: str | None) -> str | None:
    """`current` with `block` merged in, or None when it stays as it is: the block is up to date, or the user edited
    it (it is theirs now), or it is someone else's block that this tool has no record of writing."""
    existing = extract_block(current)
    if existing is None or (existing == written and existing != block):
        return merge_block(current, block)
    return None


def plan_description_changes(state: State, videos: list[dict],
                             descriptions: dict[int, Description]) -> list[DescriptionAction]:
    actions = []
    for video in videos:
        description = descriptions.get(video["id"])
        if description is None or video["id"] in state.description_rejected:
            continue
        block = render_block(description)
        if _new_description(video["additional"]["description"], block, state.descriptions.get(video["id"])) is not None:
            actions.append(DescriptionAction(video["id"], block))
    return actions


def execute_descriptions(client: PhotosClient, state: State, actions: list[DescriptionAction], budget: int) -> int:
    """Write at most `budget` descriptions, saving the state after each. Returns how many were written.

    The plan was made from the library as it was when the run started, hours ago on a first pass. So each description
    is read again just before it is written, and the decision is made from that text: what the user typed meanwhile is
    kept, a block they deleted is a rejection and one they edited is theirs."""
    done = 0
    for action in actions:
        if done >= budget:
            log.warning("write limit of %d reached, %d description(s) left for the next run", budget, len(actions) - done)
            break
        try:
            current = client.item_description(action.video_id)
            if current is None:
                log.info("description of video %d not written: it is no longer in Photos", action.video_id)
                continue
            if _learn_deletion(state, action.video_id, current):
                state.save()
                continue
            text = _new_description(current, action.block, state.descriptions.get(action.video_id))
            if text is None:
                continue
            client.set_description(action.video_id, text)
        except SynologyError as exc:
            log.error("description of video %d failed: %s", action.video_id, exc)
            continue
        state.descriptions[action.video_id] = action.block
        state.save()
        done += 1
        log.info("wrote description of video %d", action.video_id)
    return done


def delete_descriptions(client: PhotosClient, state: State) -> int:
    """Remove every block this tool wrote, keeping whatever else is in the descriptions.

    A block the user edited is theirs by now and stays. The record of a video that is gone from Photos is dropped.
    """
    removed = 0
    for video_id, written in list(state.descriptions.items()):
        try:
            current = client.item_description(video_id)
            if current is not None and extract_block(current) == written:
                client.set_description(video_id, strip_block(current))
        except SynologyError as exc:
            log.error("removing the description block of video %d failed: %s", video_id, exc)
            continue
        del state.descriptions[video_id]
        state.save()
        removed += 1
    return removed
