# System overview

**Type:** Architecture / component diagram

**Represents:** The runtime components, local data and NAS boundary for a normal run and the optional dashboard.

**Source code:** `videotag/cli.py`, `videotag/pipeline.py`, `videotag/gui.py`, `videotag/launcher.py`, `videotag/dashboard.py`, `videotag/credentials.py`, `videotag/config.py`

**Key elements shown:**
- Optional GUI launches an independent CLI run and observes local reports.
- Local face recognition and optional GPU descriptions.
- NAS writes require --apply; state and caches live on the PC.

**Explicitly out of scope:**
- Every internal module dependency; see the module map.
- Dashboard account/settings actions and one-time model downloads.

**Files:** `system-overview.drawio` is the editable layout; `system-overview.mmd` carries the same content in Mermaid. `system-overview.png` is the published image. `renders/` preserves the previous image and numbered revisions.
