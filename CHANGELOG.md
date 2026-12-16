# Changelog

All notable changes to yajirobe are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.0] - 2026-12-16

First release.

### Added

- `yajirobe check`: measures every function, sorts functions into length
  bands, and fails a change when the share of function code, or of
  functions, above a band limit rose compared with the git merge-base.
- Optional per-band targets: reported while unmet, binding once met.
- `yajirobe profile`: the spread of function lengths and the longest
  functions.
- `yajirobe init`: writes settings whose targets sit just below today's
  shares, to `yajirobe.toml` or `[tool.yajirobe]` in `pyproject.toml`.
- Text, GitHub Actions (annotations and job summary) and JSON output.
- A pre-commit hook.

[Unreleased]: https://github.com/Teaspoon-AI/yajirobe/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Teaspoon-AI/yajirobe/releases/tag/v0.1.0
