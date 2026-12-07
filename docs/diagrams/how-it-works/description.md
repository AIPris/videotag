# How videotag works

**Type:** User workflow

**Represents:** The user-facing path from an existing Photos library to searchable videos and remembered corrections.

**Source code:** `videotag/references.py`, `videotag/matcher.py`, `videotag/analysis.py`, `videotag/tagging.py`, `videotag/facelinks.py`, `videotag/descriptions.py`, `videotag/albums.py`

**Key elements shown:**
- Named photo faces supply the recognition references.
- People results and optional bilingual descriptions return to Photos.
- One shared suggestion album; corrections are remembered on the next run.

**Explicitly out of scope:**
- Cache keys, thread scheduling and individual API calls.
- Account setup and installation.

**Files:** `how-it-works.drawio` is the editable layout; `how-it-works.mmd` carries the same content in Mermaid. `how-it-works.png` is the published image. `renders/` preserves the previous image and numbered revisions.
