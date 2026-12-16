import pytest

from yajirobe.measure import Function
from yajirobe.paths import matches
from yajirobe.profile import band_labels, band_of, band_shares, share_over


def fn(length: int, own: int | None = None) -> Function:
    return Function("m.py", f"f{length}", 1, 1, length, length if own is None else own)


def test_band_of():
    bands = (15, 30, 60)
    assert [band_of(n, bands) for n in (0, 15, 16, 30, 31, 61)] == [0, 0, 1, 1, 2, 3]


def test_band_labels():
    assert band_labels((15, 30, 60)) == ["<= 15", "16-30", "31-60", "> 60"]


def test_share_over_weights_by_lines_or_by_functions():
    functions = [fn(10), fn(10), fn(10), fn(70)]
    assert share_over(functions, 15, "lines") == pytest.approx(0.7)
    assert share_over(functions, 15, "functions") == pytest.approx(0.25)


def test_lines_weight_uses_own_lines():
    functions = [fn(40, own=30), fn(10)]
    assert share_over(functions, 15, "lines") == pytest.approx(0.75)


def test_empty_codebase_has_zero_shares():
    assert share_over([], 15, "lines") == 0.0
    assert band_shares([], (15,), "functions") == [0.0, 0.0]


def test_band_shares_sum_to_one():
    shares = band_shares([fn(5), fn(20), fn(50), fn(90)], (15, 30, 60), "lines")
    assert sum(shares) == pytest.approx(1.0)
    assert shares[0] == pytest.approx(5 / 165)


@pytest.mark.parametrize("path, pattern, expected", [
    ("tests/test_a.py", "tests", True),
    ("pkg/tests/a.py", "tests", True),
    ("pkg/test_a.py", "test_*.py", True),
    ("pkg/a_test.py", "test_*.py", False),
    ("pkg/a.py", "pkg/*.py", True),
    ("pkg/sub/a.py", "pkg/*.py", False),
    ("pkg/sub/a.py", "pkg/**/*.py", True),
    ("pkg/a.py", "pkg/**/*.py", True),
    ("pkg/sub/a.py", "pkg/sub", True),
    ("other/pkg/a.py", "/pkg", False),
    ("pkg/a.py", "/pkg", True),
    ("pkgs/a.py", "pkg/", False),
])
def test_patterns(path, pattern, expected):
    assert matches(path, pattern) is expected
