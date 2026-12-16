# yajirobe

[![PyPI](https://img.shields.io/pypi/v/yajirobe)](https://pypi.org/project/yajirobe/)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/downloads/)
[![CI](https://github.com/Teaspoon-AI/yajirobe/actions/workflows/ci.yml/badge.svg)](https://github.com/Teaspoon-AI/yajirobe/actions/workflows/ci.yml)
[![yajirobe](https://img.shields.io/github/actions/workflow/status/Teaspoon-AI/yajirobe/yajirobe.yml?branch=main&label=yajirobe)](https://github.com/Teaspoon-AI/yajirobe/actions/workflows/yajirobe.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![pre-commit](https://img.shields.io/badge/pre--commit-enabled-brightgreen?logo=pre-commit&logoColor=white)](https://pre-commit.com/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

*A yajirobē (弥次郎兵衛) is a Japanese balancing toy: a figure that stays upright on one point because its weight is spread just right.*

yajirobe keeps a Python codebase's function lengths in balance. It does not
enforce a hard rule like "no function over 15 lines". It looks at how
function lengths are **distributed**, and fails a change only when that
distribution gets worse than it was on the base branch.

```
$ yajirobe check
src/app/session.py:120:5: YJR100 `Session.connect` is 34 lines (was 12), now over 30
YJR001 share of function code in functions over 30 lines rose from 27.5% to 27.6% (tolerance +0.10pp)

yajirobe: 2630 functions (code lines), base 3f9c2a1b7d04
  weight     over  share   base   change  target        status
  lines        15  53.4%  53.3%  +0.08pp   50.0%  above target
  lines        30  27.6%  27.5%  +0.12pp   20.0%  FAIL ratchet
  lines        60  10.4%  10.4%  -0.02pp       -            ok
  functions    15  16.6%  16.6%  +0.03pp       -            ok
  functions    30   5.1%   5.0%  +0.04pp       -            ok
  functions    60   1.0%   1.0%  +0.00pp       -            ok
yajirobe: failed 1 of 6 checks
```

> Status: alpha. Settings and output may still change before 1.0.

## Install

```
pip install yajirobe        # or: uv tool install yajirobe
```

Or run it without installing: `uvx yajirobe profile`. It needs Python 3.12 or
newer and git, and has no other dependencies.

## Getting started

```
yajirobe profile     # see how your function lengths are spread today
yajirobe init        # write yajirobe.toml, with targets just below today's shares
yajirobe check       # the gate, for pre-commit and CI
```

`yajirobe init --pyproject` puts the settings in `pyproject.toml` instead.

## Why a distribution, not a limit

Function lengths in real code are heavy-tailed: most functions are short, and
a few are very long. A hard limit either goes unenforced or breaks good code
into pieces just to fit. Measuring the spread works better:

- The Software Improvement Group's maintainability model sorts units into
  risk bands by size and grades a system by the **share of its code** in each
  band ([Alves, Ypma, Visser, ICSM 2010][alves]).
- The Delta Maintainability Model judges each *change* by whether it moves
  code into the low-risk band or out of it ([di Biase et al., TechDebt 2019][dmm]).
  yajirobe's ratchet works the same way.
- Longer methods are more maintenance-prone, and decomposing them helps
  ([Chowdhury, Uddin, Holmes, MSR 2022][msr]).

Weighting by lines matters. In one codebase we measured, 84% of functions
were 15 lines or shorter, but only 48% of the code in functions sat in them;
1% of the functions held 11% of that code. Counting functions alone hides the
long tail and rewards adding trivial helpers, so yajirobe reports both
weightings.

## How it judges

- **Bands.** Limits such as `[15, 30, 60]` split functions into bands:
  at most 15 lines, 16-30, 31-60, over 60.
- **Shares.** For each limit, yajirobe computes the share of the codebase
  above it, weighted two ways:
  - `lines`: the share of function code in functions longer than the limit;
  - `functions`: the share of functions longer than the limit.
- **Ratchet.** `yajirobe check` measures your working tree and the merge-base
  with the base branch. A check fails when a share **rose** by more than
  `tolerance`. New code that is better balanced than the codebase lowers the
  shares; adding a long function is fine when the same change adds or
  shortens enough code to balance it.
- **Targets** (optional). A target caps a share, such as "at most 20% of
  function code in functions over 30 lines". While the codebase is above a
  target, the target is only reported and the ratchet governs. Once the
  codebase meets a target, it fails any change that takes it back over.
  With `--no-ratchet`, targets act as plain limits. When yajirobe has no
  base to compare with (not a git repository, no base branch, or the first
  push of a branch), it skips the ratchet and only reports targets.
- **Culprits.** When a check fails, yajirobe lists the functions that moved
  into a longer band, or arrived above the first limit, longest first.

## Usage

```
yajirobe profile             # how function lengths are spread, and the longest ones
yajirobe init                # write settings from today's profile (--pyproject, --bands, --force)
yajirobe check               # the gate: exit 0 passed, 1 failed, 2 error
yajirobe check --base origin/develop
yajirobe check --output-format github   # annotations + job summary
yajirobe check --output-format json
yajirobe check --show-functions         # list functions that moved up a band even on a pass
yajirobe check --no-ratchet             # targets only
```

The base is, in order: `--base`, the `base` setting, then the first of
`origin/HEAD`, `origin/main`, `origin/master`, `main`, `master` that exists.
yajirobe compares with the merge-base of that ref and `HEAD`, and measures
the working tree, so uncommitted changes count.

## Settings

In `pyproject.toml` under `[tool.yajirobe]`, or at the top level of
`yajirobe.toml` / `.yajirobe.toml`. yajirobe uses the nearest such file at or
above the current directory, and paths are relative to the file's directory.

```toml
[tool.yajirobe]
bands = [15, 30, 60]            # band limits, in lines
count = "code"                  # "code" or "span", see below
weights = ["lines", "functions"]
tolerance = 0.001               # a share may rise by this much (0.1 percentage points)
base = "origin/main"            # default: origin/HEAD, origin/main, ... as above
include = []                    # if set, only matching paths are measured
exclude = ["tests", "test", "test_*.py", "*_test.py", "conftest.py"]   # the default
extend-exclude = ["generated"]  # added to exclude

[tool.yajirobe.targets.lines]   # optional caps, keyed by band limit
15 = 0.50
30 = 0.20
60 = 0.05

[tool.yajirobe.targets.functions]
15 = 0.15
```

Shares are written as fractions: `0.20` is 20%.

Path patterns follow gitignore: a pattern without a slash matches any path
component (`tests`, `test_*.py`); one with a slash is anchored at the project
root (`src/legacy`, `/build`). `*` stays within a component, `**` crosses
them. In a git repository, yajirobe measures the files git tracks plus
untracked files that are not ignored.

### What counts as a line

With `count = "code"` (the default), a function's length is the number of
lines in its body that hold code: not blank lines, not comment-only lines,
not docstrings. The signature and decorators do not count; a statement or
string spread over several lines counts each line. With `count = "span"`,
every physical line of the body counts, from the first statement to the
last.

A nested function counts toward its outer function's length, and is also
measured on its own. For the `lines` weighting each line is counted once,
for the innermost function it belongs to.

## Codes

| Code | Meaning |
|---|---|
| YJR001 | A share rose by more than the tolerance (ratchet). |
| YJR002 | A share went over its target. |
| YJR100 | A function moved into a longer band, or arrived above the first limit. |
| YJR900 | A file could not be parsed and was skipped. |

Only YJR001 and YJR002 fail the check; YJR100 lines name the functions behind
a failure.

## Compared with other tools

| Tool | Measures | Fails when |
|---|---|---|
| flake8-functions (`CFQ001`) | each function's physical length (default limit 100) | any function is over the limit |
| ruff / pylint (`PLR0915`) | statements per function (default limit 50) | any function is over the limit |
| xenon (on radon) | cyclomatic complexity rank per block, per module and on average | any of them is worse than the rank you set |
| yajirobe | the spread of function lengths across the codebase | the spread got worse than on the base branch |

They combine well: a generous hard limit from one of the others catches a
runaway function, and yajirobe keeps the overall balance moving the right
way.

## In CI and pre-commit

GitHub Actions, on pull requests. The ratchet needs the base branch's history:

```yaml
- uses: actions/checkout@v5
  with:
    fetch-depth: 0
- uses: astral-sh/setup-uv@v6
- run: uvx yajirobe check --output-format github --base "origin/${{ github.base_ref }}"
```

On a push to the default branch the merge-base is `HEAD` itself, so compare
with the previous tip instead: `--base "${{ github.event.before }}"`. On
the first push of a new branch that value is all zeros; yajirobe then skips
the ratchet with a notice.

pre-commit:

```yaml
- repo: https://github.com/Teaspoon-AI/yajirobe
  rev: v0.1.0
  hooks:
    - id: yajirobe
```

## Development

```
uv sync
uvx pre-commit install   # ruff, ty, file checks and yajirobe on every commit
uv run pytest
```

## License

MIT

[alves]: https://doi.org/10.1109/ICSM.2010.5609747
[dmm]: https://doi.org/10.1109/TechDebt.2019.00030
[msr]: https://arxiv.org/abs/2205.01842
