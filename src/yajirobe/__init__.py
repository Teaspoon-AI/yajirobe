"""yajirobe: keep a codebase's function lengths in balance."""

from importlib.metadata import PackageNotFoundError, version

try:
    __version__ = version("yajirobe")
except PackageNotFoundError:  # pragma: no cover - a source tree that was never installed
    __version__ = "0+unknown"
