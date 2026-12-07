# Video analysis

**Type:** Pipeline flowchart

**Represents:** The cache-aware preparation and description stages, their bounded hand-off, and twin result reuse.

**Source code:** `videotag/analysis.py`, `videotag/facecache.py`, `videotag/descache.py`, `videotag/sampling.py`, `videotag/scanner.py`, `videotag/describe.py`, `videotag/evidence.py`

**Key elements shown:**
- Face and description caches are independent; evidence can also require frames.
- One helper prepares work; a bounded queue overlaps CPU / NAS work with the caller’s GPU step.
- Saved sampling rules, optional descriptions and local evidence.
- Twins reuse missing results without overwriting per-id caches.

**Explicitly out of scope:**
- Every helper queue and cancellation operation.
- Full twin-cache/error decision tree and the separate apply-time People-link crop download.

**Files:** `video-analysis.drawio` is the editable layout; `video-analysis.mmd` carries the same content in Mermaid. `video-analysis.png` is the published image. `renders/` preserves the previous image and numbered revisions.
