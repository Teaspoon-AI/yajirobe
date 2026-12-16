import pytest

from conftest import write
from yajirobe.config import DEFAULT_EXCLUDE, ConfigError, load_config


def test_defaults_without_a_settings_file(tmp_path):
    config = load_config(tmp_path)
    assert config.root == tmp_path.resolve()
    assert config.bands == (15, 30, 60)
    assert config.weights == ("lines", "functions")
    assert config.exclude == DEFAULT_EXCLUDE


def test_reads_pyproject_table_and_finds_it_from_a_subdirectory(tmp_path):
    write(tmp_path, "pyproject.toml", """
        [tool.yajirobe]
        bands = [10, 20]
        count = "span"
        weights = ["lines"]
        tolerance = 0.0
        base = "origin/develop"
        extend-exclude = ["generated"]

        [tool.yajirobe.targets.lines]
        10 = 0.4
    """)
    (tmp_path / "pkg").mkdir()
    config = load_config(tmp_path / "pkg")
    assert config.root == tmp_path.resolve()
    assert config.bands == (10, 20)
    assert config.count == "span"
    assert config.targets == {("lines", 10): 0.4}
    assert config.base == "origin/develop"
    assert config.exclude == (*DEFAULT_EXCLUDE, "generated")


def test_pyproject_without_table_is_passed_over(tmp_path):
    write(tmp_path, "yajirobe.toml", "bands = [20]\n")
    write(tmp_path, "sub/pyproject.toml", "[project]\nname = 'x'\n")
    assert load_config(tmp_path / "sub").bands == (20,)


def test_selects_python_files_outside_excludes(tmp_path):
    write(tmp_path, "yajirobe.toml", 'include = ["src"]\n')
    config = load_config(tmp_path)
    assert config.selects("src/a.py")
    assert not config.selects("src/tests/a.py")
    assert not config.selects("src/test_a.py")
    assert not config.selects("scripts/a.py")
    assert not config.selects("src/a.txt")


@pytest.mark.parametrize("text, message", [
    ("colour = 1\n", "unknown setting"),
    ("bands = [30, 15]\n", "increasing"),
    ("bands = []\n", "increasing"),
    ("bands = [true]\n", "increasing"),
    ('weights = ["bytes"]\n', "weights"),
    ('count = "words"\n', "count"),
    ("tolerance = 5\n", "between 0 and 1"),
    ("[targets.lines]\n20 = 0.5\n", "not one of the bands"),
    ('weights = ["lines"]\n[targets.functions]\n15 = 0.5\n', "not one of the weights"),
    ("[targets.lines]\n15 = 1.5\n", "between 0 and 1"),
    ("bands = [\n", "yajirobe.toml"),
])
def test_bad_settings_are_rejected(tmp_path, text, message):
    write(tmp_path, "yajirobe.toml", text)
    with pytest.raises(ConfigError, match=message):
        load_config(tmp_path)


def test_explicit_pyproject_without_table_is_an_error(tmp_path):
    path = write(tmp_path, "pyproject.toml", "[project]\nname = 'x'\n")
    with pytest.raises(ConfigError, match="no \\[tool.yajirobe\\]"):
        load_config(tmp_path, path)
