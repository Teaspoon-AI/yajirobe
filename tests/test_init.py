import pytest

from conftest import function_source, write
from yajirobe.cli import main
from yajirobe.config import load_config
from yajirobe.init import target_below


@pytest.fixture
def code(tmp_path, monkeypatch):
    """Three 5-line functions and one 40-line function, outside git."""
    shorts = "".join(function_source(f"s{i}", 5) for i in range(3))
    write(tmp_path, "pkg/a.py", shorts + function_source("long_one", 40))
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_target_below_rounds_down_to_a_whole_percent():
    assert target_below(0.534) == 0.53
    assert target_below(0.53) == 0.53
    assert target_below(0.0) == 0.0


def test_init_writes_targets_just_below_todays_shares(code, capsys):
    assert main(["init", "--bands", "15,30"]) == 0
    assert "wrote settings for 4 functions" in capsys.readouterr().out
    config = load_config(code)
    assert config.bands == (15, 30)
    assert config.targets[("lines", 15)] == pytest.approx(0.72)
    assert config.targets[("functions", 30)] == pytest.approx(0.25)
    assert "# now 72.7%" in (code / "yajirobe.toml").read_text()


def test_init_check_passes_on_the_code_it_was_written_from(code):
    assert main(["init"]) == 0
    assert main(["check"]) == 0


def test_init_refuses_to_replace_without_force(code, capsys):
    assert main(["init"]) == 0
    assert main(["init"]) == 2
    assert "--force" in capsys.readouterr().err
    assert main(["init", "--force", "--bands", "20"]) == 0
    assert load_config(code).bands == (20,)


def test_init_appends_to_pyproject(code):
    write(code, "pyproject.toml", "[project]\nname = 'demo'\n")
    assert main(["init", "--pyproject"]) == 0
    text = (code / "pyproject.toml").read_text()
    assert text.startswith("[project]\nname = 'demo'\n\n# yajirobe settings")
    assert load_config(code).targets[("lines", 15)] == pytest.approx(0.72)
    assert main(["init", "--pyproject"]) == 2


def test_init_pyproject_must_exist(code, capsys):
    assert main(["init", "--pyproject"]) == 2
    assert "does not exist" in capsys.readouterr().err


def test_init_rejects_bad_bands(code, capsys):
    with pytest.raises(SystemExit):
        main(["init", "--bands", "30,15"])
    assert "increasing" in capsys.readouterr().err
