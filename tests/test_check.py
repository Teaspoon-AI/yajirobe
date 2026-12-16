import pytest

from conftest import function_source, write
from yajirobe.check import _target_binds, run_check
from yajirobe.config import load_config
from yajirobe.gitbase import GitError, parse_batch


def gate(result, weighting, limit):
    return next(g for g in result.gates if (g.weighting, g.limit) == (weighting, limit))


@pytest.fixture
def project(repo):
    """A repo whose main branch holds four 5-line functions and one 20-line one."""
    write(repo.root, "yajirobe.toml", "bands = [15]\ntolerance = 0.0\n")
    shorts = "".join(function_source(f"s{i}", 5) for i in range(4))
    write(repo.root, "pkg/a.py", shorts + function_source("medium", 20))
    repo.commit("base")
    repo.git("checkout", "-q", "-b", "feature")
    return repo


def test_unchanged_tree_passes(project):
    result = run_check(load_config(project.root))
    assert result.passed
    assert result.base_commit == project.git("rev-parse", "main")
    assert gate(result, "lines", 15).share == pytest.approx(0.5)


def test_new_long_function_fails_the_ratchet_and_is_named(project):
    write(project.root, "pkg/b.py", function_source("longer", 30))
    result = run_check(load_config(project.root))
    assert not result.passed
    assert gate(result, "lines", 15).ratchet_failed
    assert [c.function.qualname for c in result.culprits] == ["longer"]
    assert result.culprits[0].was is None


def test_long_function_balanced_by_short_code_passes(project):
    shorts = "".join(function_source(f"t{i}", 5) for i in range(8))
    write(project.root, "pkg/b.py", function_source("longer", 30) + shorts)
    result = run_check(load_config(project.root))
    assert result.passed
    assert [c.function.qualname for c in result.culprits] == ["longer"]


def test_function_growing_into_a_longer_band_is_named(project):
    text = (project.root / "pkg/a.py").read_text()
    write(project.root, "pkg/a.py", text.replace(function_source("s0", 5), function_source("s0", 18)))
    result = run_check(load_config(project.root))
    assert not result.passed
    assert [(c.function.qualname, c.was) for c in result.culprits] == [("s0", 5)]


def test_shortening_passes(project):
    write(project.root, "pkg/a.py", function_source("medium", 10))
    assert run_check(load_config(project.root)).passed


def test_tolerance_allows_a_small_rise(project):
    write(project.root, "yajirobe.toml", "bands = [15]\ntolerance = 0.2\n")
    write(project.root, "pkg/b.py", function_source("longer", 16))
    assert run_check(load_config(project.root)).passed


def test_ratchet_counts_committed_and_untracked_changes(project):
    write(project.root, "pkg/b.py", function_source("longer", 30))
    project.commit("feature work")
    assert not run_check(load_config(project.root)).passed


def test_base_setting_and_missing_base(project):
    config = load_config(project.root)
    assert run_check(config, base_ref="feature").base_commit == project.git("rev-parse", "HEAD")
    with pytest.raises(GitError, match="not a commit"):
        run_check(config, base_ref="nope")


def test_all_zero_base_skips_the_ratchet(project):
    write(project.root, "pkg/b.py", function_source("longer", 30))
    result = run_check(load_config(project.root), base_ref="0" * 40)
    assert result.base_commit is None
    assert "all-zero commit" in result.notices[0]
    assert result.passed


def test_no_base_branch_skips_ratchet_and_only_reports_targets(repo):
    write(repo.root, "yajirobe.toml", "bands = [15]\n[targets.lines]\n15 = 0.1\n")
    write(repo.root, "a.py", function_source("medium", 20))
    repo.commit()
    repo.git("branch", "-m", "trunk")
    result = run_check(load_config(repo.root))
    assert result.base_commit is None
    assert "no base branch found" in result.notices[0]
    assert gate(result, "lines", 15).over_target
    assert result.passed


def test_no_ratchet_makes_targets_limits(project):
    write(project.root, "yajirobe.toml", "bands = [15]\n[targets.lines]\n15 = 0.4\n")
    result = run_check(load_config(project.root), ratchet=False)
    assert gate(result, "lines", 15).target_failed
    assert not result.passed


def test_target_met_at_base_and_lost_fails(project):
    write(project.root, "yajirobe.toml", "bands = [15]\ntolerance = 0.5\n[targets.lines]\n15 = 0.55\n")
    write(project.root, "pkg/b.py", function_source("longer", 30))
    result = run_check(load_config(project.root))
    assert gate(result, "lines", 15).target_failed
    assert not gate(result, "lines", 15).ratchet_failed


def test_outside_git_measures_the_walked_tree(tmp_path):
    write(tmp_path, "yajirobe.toml", "bands = [15]\n[targets.functions]\n15 = 0.5\n")
    write(tmp_path, "a.py", function_source("medium", 20) + function_source("short", 3))
    write(tmp_path, ".venv/lib.py", function_source("vendored", 99))
    result = run_check(load_config(tmp_path))
    assert "not a git repository" in result.notices[0]
    assert len(result.head.functions) == 2
    assert result.passed


def test_unparsable_file_is_reported_and_skipped(project):
    write(project.root, "pkg/broken.py", "def f(:\n")
    result = run_check(load_config(project.root))
    assert [path for path, _ in result.head.errors] == ["pkg/broken.py"]
    assert result.passed


def test_project_in_a_subdirectory_of_the_repo(repo):
    write(repo.root, "app/yajirobe.toml", "bands = [15]\ntolerance = 0.0\n")
    write(repo.root, "app/a.py", function_source("short", 5))
    write(repo.root, "other/b.py", function_source("elsewhere", 50))
    repo.commit()
    repo.git("checkout", "-q", "-b", "feature")
    write(repo.root, "app/a.py", function_source("short", 5) + function_source("long", 40))
    result = run_check(load_config(repo.root / "app"))
    assert [c.function.path for c in result.culprits] == ["a.py"]
    assert not result.passed


@pytest.mark.parametrize("was, limits, binds", [
    (None, False, False),
    (None, True, True),
    (0.1, False, True),
    (0.2, False, True),
    (0.3, False, False),
    (0.3, True, False),
])
def test_target_binds_once_met_or_as_a_limit(was, limits, binds):
    assert _target_binds(was, 0.2, limits) is binds


def test_parse_batch():
    data = b"abc blob 3\nxyz\nabc missing\ndef blob 0\n\n"
    assert parse_batch(data) == [b"xyz", b"", b""]
