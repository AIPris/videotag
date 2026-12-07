# Feedback from edits in Photos

**Type:** Feedback event map

**Represents:** How user edits become confirmations, rejections and ownership decisions on later runs.

**Source code:** `videotag/tagging.py`, `videotag/facelinks.py`, `videotag/descriptions.py`, `videotag/albums.py`, `videotag/state.py`

**Key elements shown:**
- Manual confirmation, missing tool tags and missing tool People links.
- Removed versus edited description blocks.
- The single suggestion album and tool/user ownership boundary.
- A deletion of a tool face can add rejection even for a confirmed pair.

**Explicitly out of scope:**
- A strict state machine: confirmed and rejected are independent records and can overlap.
- The recognition thresholds and all matching transitions; see architecture.md.
- The undo command’s complete execution flow.

**Files:** `feedback-states.drawio` is the editable layout; `feedback-states.mmd` carries the same content in Mermaid. `feedback-states.png` is the published image. `renders/` preserves the previous image and numbered revisions.
