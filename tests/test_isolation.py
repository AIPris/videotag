"""The tests run against a throw-away data home, whatever the machine they run on holds."""
import importlib
import pkgutil
import tempfile
from pathlib import Path

import videotag
from videotag import config

PACKAGE_DIR = Path(videotag.__file__).parent.resolve()
TEMP_DIR = Path(tempfile.gettempdir()).resolve()


def paths_bound_at_import() -> list[tuple[str, Path]]:
    """Every `Path` a module of the package holds at module level (`__main__` would run the program)."""
    found = []
    for info in pkgutil.iter_modules(videotag.__path__):
        if info.name == "__main__":
            continue
        module = importlib.import_module(f"videotag.{info.name}")
        found += [(f"videotag.{info.name}.{name}", value) for name, value in vars(module).items() if isinstance(value, Path)]
    return found


def test_the_data_home_of_the_tests_is_a_temporary_folder():
    assert config.HOME.resolve().is_relative_to(TEMP_DIR)


def test_every_path_bound_at_import_lies_in_a_temporary_folder_or_in_the_package():
    """Data paths follow the temporary data home (or a test's own folder); the package's assets stay where they are."""
    outside = [f"{name} = {path}" for name, path in paths_bound_at_import()
               if not path.resolve().is_relative_to(TEMP_DIR) and not path.resolve().is_relative_to(PACKAGE_DIR)]
    assert paths_bound_at_import() and outside == []
