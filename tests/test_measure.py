import textwrap

import pytest

from yajirobe.measure import ParseError, measure_source


def measure(text: str, count: str = "code"):
    functions = measure_source(textwrap.dedent(text).encode(), "m.py", count)
    return {f.qualname: f for f in functions}


def test_counts_code_lines_only():
    fns = measure('''
        @decorator
        def f(
            a,
            b,
        ):
            """Docstring
            over two lines."""
            # a comment

            x = a
            return x
    ''')
    assert fns["f"].length == 2
    assert fns["f"].line == 3


def test_span_counts_every_physical_body_line():
    fns = measure('''
        def f():
            """Doc."""
            # comment

            return 1
    ''', count="span")
    assert fns["f"].length == 4


def test_multiline_expression_counts_each_line():
    fns = measure('''
        def f():
            return [
                1,
                2,
            ]
    ''')
    assert fns["f"].length == 4


def test_one_line_function_is_one_line():
    assert measure("def f(): return 1\n")["f"].length == 1


def test_nested_functions_count_in_outer_length_but_lines_are_owned_once():
    fns = measure('''
        def outer():
            a = 1
            def inner():
                b = 2
                return b
            return inner
    ''')
    assert fns["outer"].length == 5
    assert fns["outer.inner"].length == 2
    assert fns["outer"].own == 3
    assert fns["outer"].own + fns["outer.inner"].own == fns["outer"].length


def test_qualnames_for_methods_async_and_repeats():
    fns = measure('''
        class C:
            def m(self):
                pass

            async def a(self):
                pass

        def f():
            pass

        def f():
            pass
    ''')
    assert set(fns) == {"C.m", "C.a", "f", "f#2"}
    assert fns["C.m"].col == 5


def test_functions_inside_if_blocks_keep_their_scope():
    fns = measure('''
        if True:
            def f():
                pass
    ''')
    assert set(fns) == {"f"}


def test_syntax_error_raises_parse_error():
    with pytest.raises(ParseError, match="line 1"):
        measure("def f(:\n")


def test_invalid_escape_warning_is_not_printed(capsys):
    measure('def f():\n    return "\\d"\n')
    assert capsys.readouterr().err == ""
