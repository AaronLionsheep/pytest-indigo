import textwrap
from collections.abc import Callable
from pathlib import Path

import pytest

WriteStubs = Callable[..., Path]


@pytest.fixture()
def write_stubs(tmp_path: Path) -> WriteStubs:
    """Write a stubs package, ``write_stubs(init="...", utils="...")``, and return its path."""

    def _write(init: str = "", **submodules: str) -> Path:
        path = tmp_path / "indigo-stubs"
        path.mkdir(exist_ok=True)
        (path / "__init__.pyi").write_text(textwrap.dedent(init))
        for name, source in submodules.items():
            (path / f"{name}.pyi").write_text(textwrap.dedent(source))
        return path

    return _write
