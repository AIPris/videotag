import atexit
import os
import shutil
import tempfile

# Before anything imports the package: every data path it binds at import time (state, caches, models, log, reports)
# then lies in a throw-away folder, so a test that forgets to patch one can never touch the real data home.
_TEST_HOME = tempfile.mkdtemp(prefix="videotag-tests-")
os.environ["VIDEOTAG_HOME"] = _TEST_HOME
atexit.register(shutil.rmtree, _TEST_HOME, ignore_errors=True)

import keyring  # noqa: E402
import pytest  # noqa: E402
from keyring.backend import KeyringBackend  # noqa: E402
from keyring.errors import PasswordDeleteError  # noqa: E402

from videotag import accounts, config  # noqa: E402
from videotag.credentials import ENV_NAMES  # noqa: E402


class MemoryKeyring(KeyringBackend):
    """A credential store that lives in memory, so tests can never read or overwrite the real login."""

    priority = 1

    def __init__(self):
        super().__init__()
        self.store = {}

    def set_password(self, service, username, password):
        self.store[(service, username)] = password

    def get_password(self, service, username):
        return self.store.get((service, username))

    def delete_password(self, service, username):
        if (service, username) not in self.store:
            raise PasswordDeleteError("not found")
        del self.store[(service, username)]


@pytest.fixture(autouse=True)
def isolated_secrets(monkeypatch):
    """Every test gets an empty in-memory vault and no login in the environment."""
    previous = keyring.get_keyring()
    memory = MemoryKeyring()
    keyring.set_keyring(memory)
    for name in (*ENV_NAMES.values(), *(f"{n}_FILE" for n in ENV_NAMES.values()), "VIDEOTAG_ALLOW_INSECURE_HTTP"):
        monkeypatch.delenv(name, raising=False)
    yield memory
    keyring.set_keyring(previous)


@pytest.fixture(autouse=True)
def isolated_data_home(monkeypatch, tmp_path_factory):
    """Whatever a test does with "the" data home, it is a temporary one: no test can move the real state, caches or log."""
    home = tmp_path_factory.mktemp("data-home")
    layout = accounts.Layout(state=home / "state", reports=home / "reports", cache=home / "cache", logs=home / "logs",
                             parked=home / "accounts")
    monkeypatch.setattr(accounts, "default_layout", lambda: layout)
    monkeypatch.setattr(config, "SETTINGS_FILE", home / "settings.json")
    return layout
