# Credential lookup and account setup

**Type:** Flowchart

**Represents:** Verified account setup, environment-before-vault lookup and the runtime account guard.

**Source code:** `videotag/credentials.py`, `videotag/accounts.py`, `videotag/admin.py`, `videotag/cli.py`, `videotag/gui.py`

**Key elements shown:**
- Verified setup precedes switching local account data and storing credentials.
- Direct environment values override _FILE; any partial or invalid login stops lookup.
- Secure vault lookup only when no environment login is provided.
- Runtime guard prevents using one account’s saved ids with another login.

**Explicitly out of scope:**
- Legacy-file migration, credential deletion and every keyring backend.
- Detailed folder rollback and TLS configuration.

**Files:** `credentials.drawio` is the editable layout; `credentials.mmd` carries the same content in Mermaid. `credentials.png` is the published image. `renders/` preserves the previous image and numbered revisions.
