"""gitignore-style path patterns, matched against "/"-separated relative paths.

A pattern without a slash matches any path component, so ``tests`` excludes
every ``tests`` directory and ``test_*.py`` every such file. A pattern with a
slash (a leading one included) is anchored at the project root and also
matches everything under a directory it names. ``*`` stays within one path
component, ``**`` crosses them.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from fnmatch import fnmatchcase
from functools import cache

_GLOB = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}


def matches_any(path: str, patterns: Iterable[str]) -> bool:
    return any(matches(path, pattern) for pattern in patterns)


def matches(path: str, pattern: str) -> bool:
    anchored = "/" in pattern.rstrip("/")
    pattern = pattern.strip("/")
    if not anchored:
        return any(fnmatchcase(part, pattern) for part in path.split("/"))
    return _regex(pattern).fullmatch(path) is not None


@cache
def _regex(pattern: str) -> re.Pattern[str]:
    parts = re.split(r"(\*\*/|\*\*|\*|\?)", pattern)
    body = "".join(_GLOB.get(part, re.escape(part)) for part in parts)
    return re.compile(body + "(?:/.*)?")
