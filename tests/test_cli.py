import json

import pytest

from conftest import function_source, write
from yajirobe.cli import main
from yajirobe.report import annotation


@pytest.fixture
def failing(repo, monkeypatch):
    """A feature branch that adds one long function to a short codebase."""
    write(repo.root, "yajirobe.toml", "bands = [15, 30]\n")
    write(repo.root, "a.py", function_source("short", 5))
    repo.commit()
    repo.git("checkout", "-q", "-b", "feature")
    write(repo.root, "b.py", function_source("long_one", 40))
    monkeypatch.chdir(repo.root)
    return repo


def test_check_text_output_and_exit_code(failing, capsys):
    assert main(["check"]) == 1
    out = capsys.readouterr().out
    assert "b.py:1:1: YJR100 `long_one` is 40 lines (new), over 30" in out
    assert "YJR001 share of function code in functions over 15 lines rose from 0.0% to 88.9%" in out
    assert "yajirobe: failed 4 of 4 checks" in out


def test_check_passes_with_no_ratchet(failing, capsys):
    assert main(["check", "--no-ratchet"]) == 0
    assert "ratchet off" in capsys.readouterr().out


def test_check_json(failing, capsys):
    assert main(["check", "--output-format", "json"]) == 1
    data = json.loads(capsys.readouterr().out)
    assert data["passed"] is False
    assert data["culprits"][0]["function"]["qualname"] == "long_one"
    assert {g["weighting"] for g in data["gates"]} == {"lines", "functions"}


def test_check_github_annotations_and_summary(failing, capsys, tmp_path, monkeypatch):
    summary = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    assert main(["check", "--output-format", "github"]) == 1
    out = capsys.readouterr().out
    assert "::warning title=YJR100,file=b.py,line=1,col=1::`long_one`" in out
    assert "::error title=YJR001::" in out
    assert "| lines | 15 |" in summary.read_text()


def test_profile(failing, capsys):
    assert main(["profile", "--top", "1"]) == 0
    out = capsys.readouterr().out
    assert "2 functions, 45 lines in functions" in out
    assert "40  b.py:1 long_one" in out


def test_profile_json(failing, capsys):
    assert main(["profile", "--output-format", "json", "--top", "0"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["bands"]["functions"] == {"<= 15": 0.5, "16-30": 0.0, "> 30": 0.5}


def test_config_error_exits_2(tmp_path, monkeypatch, capsys):
    write(tmp_path, "yajirobe.toml", "colour = 1\n")
    monkeypatch.chdir(tmp_path)
    assert main(["check"]) == 2
    assert "unknown setting" in capsys.readouterr().err


def test_annotation_escaping():
    assert annotation("error", "50% done\nnext", title="a,b:c") == "::error title=a%2Cb%3Ac::50%25 done%0Anext"
