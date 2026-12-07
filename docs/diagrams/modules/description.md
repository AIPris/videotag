# Module map

**Type:** Architecture / responsibility map

**Represents:** The main entry points, orchestration and responsibility groups in the current codebase.

**Source code:** `videotag/`

**Key elements shown:**
- CLI and optional GUI with detached process launching.
- Pipeline delegates recognition, analysis and output planning/execution.
- Current caching, account, reporting and dashboard modules.

**Explicitly out of scope:**
- Every import and helper function.
- NAS endpoint details and individual GUI routes.

**Files:** `modules.drawio` is the editable layout; `modules.mmd` carries the same content in Mermaid. `modules.png` is the published image. `renders/` preserves the previous image and numbered revisions.
