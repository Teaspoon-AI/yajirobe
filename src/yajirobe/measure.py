"""Count the lines of every function in a Python source file."""

from __future__ import annotations

import ast
import io
import tokenize
import warnings
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

type FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
SCOPES = (*DEFS, ast.ClassDef)
COUNT_MODES = ("code", "span")
_NOT_CODE = frozenset({
    tokenize.COMMENT, tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
    tokenize.DEDENT, tokenize.ENDMARKER, tokenize.ENCODING,
})


class ParseError(Exception):
    """A source file could not be parsed."""


@dataclass(frozen=True)
class Function:
    """One function or method.

    ``length`` is what the function is judged by: its counted body lines,
    nested functions included. ``own`` is the lines no nested function
    claims, so summing ``own`` over a file counts each line once.
    """

    path: str
    qualname: str
    line: int
    col: int
    length: int
    own: int


def measure_source(source: bytes, path: str, count: str = "code") -> list[Function]:
    """Measure every function in *source*. *count* is "code" or "span"."""
    tree = _parse(source, path)
    counted = _counted_lines(source, tree, count)
    defs = list(_walk_defs(tree, ""))
    names = _unique(name for name, _ in defs)
    nodes = [node for _, node in defs]
    bodies = [_body_lines(node, counted) for node in nodes]
    owns = _own_counts(nodes, bodies)
    return [
        Function(path, name, node.lineno, node.col_offset + 1, len(body), own)
        for name, node, body, own in zip(names, nodes, bodies, owns, strict=True)
    ]


def _parse(source: bytes, path: str) -> ast.Module:
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(source, filename=path)
    except SyntaxError as exc:
        raise ParseError(f"{exc.msg} (line {exc.lineno})") from exc
    except ValueError as exc:
        raise ParseError(str(exc)) from exc


def _counted_lines(source: bytes, tree: ast.Module, count: str) -> frozenset[int]:
    """The lines that count: code lines, or every physical line for "span"."""
    if count == "span":
        return frozenset(range(1, source.count(b"\n") + 2))
    return frozenset(_code_lines(source) - _docstring_lines(tree))


def _code_lines(source: bytes) -> set[int]:
    """Lines holding a token that is not a comment or whitespace."""
    lines: set[int] = set()
    try:
        for tok in tokenize.tokenize(io.BytesIO(source).readline):
            if tok.type not in _NOT_CODE:
                lines.update(range(tok.start[0], tok.end[0] + 1))
    except (tokenize.TokenError, SyntaxError) as exc:
        raise ParseError(f"could not tokenize: {exc}") from exc
    return lines


def _docstring_lines(tree: ast.Module) -> set[int]:
    lines: set[int] = set()
    for node in ast.walk(tree):
        doc = _docstring_node(node)
        if doc is not None:
            lines.update(range(doc.lineno, _end(doc) + 1))
    return lines


def _docstring_node(node: ast.AST) -> ast.Expr | None:
    if not isinstance(node, (ast.Module, *SCOPES)) or not node.body:
        return None
    first = node.body[0]
    if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
        return first if isinstance(first.value.value, str) else None
    return None


def _walk_defs(node: ast.AST, prefix: str) -> Iterator[tuple[str, FunctionNode]]:
    """Yield (qualname, node) for every function, outer before inner."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, SCOPES):
            name = prefix + child.name
            if isinstance(child, DEFS):
                yield name, child
            yield from _walk_defs(child, name + ".")
        else:
            yield from _walk_defs(child, prefix)


def _unique(names: Iterable[str]) -> list[str]:
    """Number repeated qualnames (overloads, redefinitions): f, f#2, f#3."""
    seen: Counter[str] = Counter()
    out = []
    for name in names:
        seen[name] += 1
        out.append(name if seen[name] == 1 else f"{name}#{seen[name]}")
    return out


def _body_lines(node: FunctionNode, counted: frozenset[int]) -> frozenset[int]:
    """Counted lines from the first body statement to the end of the function."""
    first = node.body[0].lineno
    return frozenset(n for n in range(first, _end(node) + 1) if n in counted)


def _own_counts(nodes: list[FunctionNode], bodies: list[frozenset[int]]) -> list[int]:
    """How many of each function's lines no nested function claims."""
    owner: dict[int, int] = {}
    by_extent = sorted(range(len(nodes)), key=lambda i: _extent(nodes[i]), reverse=True)
    for i in by_extent:
        owner.update(dict.fromkeys(bodies[i], i))
    counts = Counter(owner.values())
    return [counts[i] for i in range(len(nodes))]


def _extent(node: FunctionNode) -> int:
    return _end(node) - node.lineno


def _end(node: ast.stmt) -> int:
    """A statement's last line; always set on nodes ast.parse returns."""
    return node.end_lineno if node.end_lineno is not None else node.lineno
