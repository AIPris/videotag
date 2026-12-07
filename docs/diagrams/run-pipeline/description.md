# One run

**Type:** Flowchart

**Represents:** The normal run sequence, including dry-run slicing, live reporting, planning and the apply boundary.

**Source code:** `videotag/cli.py`, `videotag/pipeline.py`, `videotag/analysis.py`, `videotag/tagging.py`, `videotag/facelinks.py`, `videotag/descriptions.py`, `videotag/albums.py`

**Key elements shown:**
- Account guard and lock precede NAS work.
- References, feedback, ordered video results and all four pure planners.
- Dry runs still produce local artifacts; apply persists feedback and writes capped changes.
- Album membership follows successful tag writes; both modes save a final report.

**Explicitly out of scope:**
- Detailed cache branches; see video analysis.
- Individual API retries and every early-exit error.

**Files:** `run-pipeline.drawio` is the editable layout; `run-pipeline.mmd` carries the same content in Mermaid. `run-pipeline.png` is the published image. `renders/` preserves the previous image and numbered revisions.
