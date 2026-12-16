import os
import subprocess
import textwrap
from pathlib import Path

import pytest

GIT_ENV = {
    "GIT_AUTHOR_NAME": "test", "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "test", "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(textwrap.dedent(text))
    return path


def function_source(name: str, lines: int) -> str:
    """A function whose body is *lines* code lines."""
    body = "".join(f"    v{i} = {i}\n" for i in range(lines))
    return f"def {name}():\n{body}"


class Repo:
    def __init__(self, root: Path, gitconfig: Path):
        self.root = root
        # An empty file, not os.devnull: the user's and the system's git
        # settings (autocrlf, default branch, hooks) stay out of the tests.
        self.env = {**os.environ, **GIT_ENV, "GIT_CONFIG_GLOBAL": str(gitconfig), "GIT_CONFIG_NOSYSTEM": "1"}
        self.git("init", "-q", "-b", "main")

    def git(self, *args: str) -> str:
        env = self.env
        out = subprocess.run(["git", *args], cwd=self.root, env=env, check=True, capture_output=True, text=True)
        return out.stdout.strip()

    def commit(self, message: str = "commit") -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")


@pytest.fixture
def repo(tmp_path_factory: pytest.TempPathFactory) -> Repo:
    gitconfig = tmp_path_factory.mktemp("gitconfig") / "empty"
    gitconfig.write_text("")
    return Repo(tmp_path_factory.mktemp("repo"), gitconfig)
