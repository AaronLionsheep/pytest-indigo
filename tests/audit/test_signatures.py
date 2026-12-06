import ast
import inspect
import logging
import os
import textwrap

import pytest

from pytest_indigo.audit.signatures import (
    UNSPECIFIED,
    Param,
    ParamKind,
    compare,
    runtime_params,
    stub_params,
)
from pytest_indigo.decorators import (
    min_api_version,
    not_implemented,
    partially_implemented,
)

POSITIONAL_ONLY = ParamKind.POSITIONAL_ONLY
REGULAR = ParamKind.POSITIONAL_OR_KEYWORD
VAR_POSITIONAL = ParamKind.VAR_POSITIONAL
KEYWORD_ONLY = ParamKind.KEYWORD_ONLY
VAR_KEYWORD = ParamKind.VAR_KEYWORD


def stub(source: str) -> tuple[Param, ...]:
    return stub_params(ast.parse(textwrap.dedent(source)).body[0])


def p(name: str, kind: ParamKind = REGULAR, default: str | None = None) -> Param:
    return Param(name, kind, default)


def drift(stub_source: str, runtime_function) -> list[str]:
    return compare(stub(stub_source), runtime_params(runtime_function))


# MARK: stub_params()
class TestStubParams:
    def test_no_parameters(self):
        assert stub("def f(): ...") == ()

    def test_regular(self):
        assert stub("def f(self, a, b): ...") == (p("self"), p("a"), p("b"))

    def test_positional_only(self):
        assert stub("def f(a, b, /, c): ...") == (
            p("a", POSITIONAL_ONLY),
            p("b", POSITIONAL_ONLY),
            p("c"),
        )

    def test_defaults_apply_to_the_last_positional_parameters(self):
        assert stub("def f(a, b=1, c='x'): ...") == (
            p("a"),
            p("b", default="1"),
            p("c", default="'x'"),
        )

    def test_defaults_across_positional_only_and_regular(self):
        assert stub("def f(a, b=1, /, c=2): ...") == (
            p("a", POSITIONAL_ONLY),
            p("b", POSITIONAL_ONLY, "1"),
            p("c", default="2"),
        )

    def test_default_is_unparsed_source(self):
        assert stub('def f(a="x", b=..., c=-1, d=None, e=logging.INFO): ...') == (
            p("a", default="'x'"),
            p("b", default=UNSPECIFIED),
            p("c", default="-1"),
            p("d", default="None"),
            p("e", default="logging.INFO"),
        )

    def test_var_positional(self):
        assert stub("def f(a, *args): ...") == (p("a"), p("args", VAR_POSITIONAL))

    def test_keyword_only_with_and_without_defaults(self):
        assert stub("def f(*, a, b=2): ...") == (
            p("a", KEYWORD_ONLY),
            p("b", KEYWORD_ONLY, "2"),
        )

    def test_keyword_only_after_var_positional(self):
        assert stub("def f(*args, a): ...") == (
            p("args", VAR_POSITIONAL),
            p("a", KEYWORD_ONLY),
        )

    def test_var_keyword(self):
        assert stub("def f(**kwargs): ...") == (p("kwargs", VAR_KEYWORD),)

    def test_every_kind_in_order(self):
        assert stub("def f(a, /, b, c=1, *args, d, e=2, **kw): ...") == (
            p("a", POSITIONAL_ONLY),
            p("b"),
            p("c", default="1"),
            p("args", VAR_POSITIONAL),
            p("d", KEYWORD_ONLY),
            p("e", KEYWORD_ONLY, "2"),
            p("kw", VAR_KEYWORD),
        )

    def test_async_def(self):
        assert stub("async def f(self, a=1): ...") == (p("self"), p("a", default="1"))


# MARK: runtime_params()
class TestRuntimeParams:
    def test_plain_function(self):
        def func(self, a, /, b, c=1, *args, d, e="x", **kw): ...

        assert runtime_params(func) == (
            p("self", POSITIONAL_ONLY),
            p("a", POSITIONAL_ONLY),
            p("b"),
            p("c", default="1"),
            p("args", VAR_POSITIONAL),
            p("d", KEYWORD_ONLY),
            p("e", KEYWORD_ONLY, "'x'"),
            p("kw", VAR_KEYWORD),
        )

    def test_no_parameters(self):
        def func(): ...

        assert runtime_params(func) == ()

    def test_defaults_are_reprs(self):
        def func(a=None, b="", c=(1, 2), d=logging.INFO): ...

        assert [param.default for param in runtime_params(func)] == [
            "None",
            "''",
            "(1, 2)",
            "20",
        ]

    @pytest.mark.parametrize(
        "decorate",
        [
            pytest.param(not_implemented, id="not_implemented"),
            pytest.param(partially_implemented(), id="partially_implemented"),
            pytest.param(min_api_version("2.4"), id="min_api_version"),
            pytest.param(
                lambda f: min_api_version("2.4")(not_implemented(f)), id="stacked"
            ),
        ],
    )
    def test_decorators_are_seen_through(self, decorate):
        def func(self, a, b=1): ...

        assert runtime_params(decorate(func)) == (
            p("self"),
            p("a"),
            p("b", default="1"),
        )

    def test_method_on_the_class_includes_self(self):
        class Thing:
            def run(self, a): ...

        assert runtime_params(Thing.run) == (p("self"), p("a"))

    def test_c_callable_without_a_signature(self):
        with pytest.raises(ValueError):
            inspect.signature(max)

        assert runtime_params(max) is None

    def test_not_a_callable(self):
        assert runtime_params(1) is None

    def test_value_error_is_none(self, monkeypatch):
        def broken(function):
            raise ValueError

        monkeypatch.setattr(inspect, "signature", broken)

        assert runtime_params(lambda: None) is None

    def test_c_callable_with_a_signature(self):
        # len() has a readable signature on every supported Python; dict.keys only from 3.13
        assert runtime_params(len) == (p("obj", POSITIONAL_ONLY),)


# MARK: compare() parameters
class TestCompareParameters:
    def test_identical(self):
        def func(self, a, /, b=1, *args, c, d=None, **kw): ...

        assert drift("def f(self, a, /, b=1, *args, c, d=None, **kw): ...", func) == []

    def test_no_parameters(self):
        assert compare((), ()) == []

    def test_leading_self_ignored_on_the_runtime_side(self):
        def func(self, a): ...

        assert drift("def f(a): ...", func) == []

    def test_leading_cls_ignored_on_the_runtime_side(self):
        def func(cls, a): ...

        assert drift("def f(a): ...", func) == []

    def test_module_function_in_the_stub_against_a_mock_method(self):
        class Mock:
            def run(self, a): ...

        assert drift("def run(a): ...", Mock().run) == []
        assert drift("def run(a): ...", Mock.run) == []

    @pytest.mark.parametrize("name", ["self", "cls"])
    def test_leading_self_or_cls_ignored_on_the_stub_side(self, name):
        def func(a): ...

        assert drift(f"def f({name}, a): ...", func) == []

    def test_self_only_ignored_when_first(self):
        def func(a, self): ...

        assert drift("def f(a): ...", func) == ["extra `self`"]

    def test_missing_parameter(self):
        def func(a): ...

        assert drift("def f(a, b): ...", func) == ["missing `b`"]

    def test_missing_var_positional(self):
        def func(a): ...

        assert drift("def f(a, *args): ...", func) == ["missing `*args`"]

    def test_missing_var_keyword(self):
        def func(a): ...

        assert drift("def f(a, **kwargs): ...", func) == ["missing `**kwargs`"]

    def test_missing_keyword_only_parameter(self):
        def func(a): ...

        assert drift("def f(a, *, b): ...", func) == ["missing `b`"]

    def test_extra_parameter(self):
        def func(a, b): ...

        assert drift("def f(a): ...", func) == ["extra `b`"]

    def test_extra_var_positional_and_var_keyword(self):
        def func(a, *args, **kwargs): ...

        assert drift("def f(a): ...", func) == ["extra `*args`", "extra `**kwargs`"]

    def test_kind_differs(self):
        def func(a, *, b): ...

        assert drift("def f(a, b): ...", func) == [
            "`b` is keyword-only, the stub's is positional or keyword"
        ]

    def test_positional_only_differs(self):
        def func(a, /): ...

        assert drift("def f(a): ...", func) == [
            "`a` is positional-only, the stub's is positional or keyword"
        ]

    def test_var_positional_differs_from_regular(self):
        def func(*a): ...

        assert drift("def f(a): ...", func) == [
            "`a` is *args, the stub's is positional or keyword"
        ]

    def test_order_differs(self):
        def func(b, a): ...

        assert drift("def f(a, b): ...", func) == [
            "order is (b, a), the stub's is (a, b)"
        ]

    def test_order_ignores_missing_and_extra(self):
        def func(c, b, x): ...

        assert drift("def f(a, b, c): ...", func) == [
            "missing `a`",
            "extra `x`",
            "order is (c, b), the stub's is (b, c)",
        ]

    def test_several_kinds_of_drift_in_order(self):
        def func(a=1, c=2, x=0): ...

        assert drift("def f(a, b, c=3): ...", func) == [
            "`a` defaults to `1`, the stub's has no default",
            "missing `b`",
            "`c` defaults to `2`, the stub's to `3`",
            "extra `x`",
        ]


# MARK: compare() defaults
class TestCompareDefaults:
    def test_equal_defaults(self):
        def func(a=None, b=1): ...

        assert drift("def f(a=None, b=1): ...", func) == []

    def test_default_only_in_the_mock(self):
        def func(name=""): ...

        assert drift("def f(name): ...", func) == [
            "`name` defaults to `''`, the stub's has no default"
        ]

    def test_default_only_in_the_stub(self):
        def func(name): ...

        assert drift("def f(name=None): ...", func) == [
            "`name` has no default, the stub's defaults to `None`"
        ]

    def test_different_defaults(self):
        def func(a=1): ...

        assert drift("def f(a=2): ...", func) == [
            "`a` defaults to `1`, the stub's to `2`"
        ]

    def test_literals_with_different_spelling_are_equal(self):
        def func(a="", b="x", c=(1, 2), d=0.5): ...

        assert drift("def f(a=\"\", b='x', c=(1,2), d=.5): ...", func) == []

    def test_empty_string_against_none_differs(self):
        def func(a=""): ...

        assert drift("def f(a=None): ...", func) == [
            "`a` defaults to `''`, the stub's to `None`"
        ]

    def test_ellipsis_accepts_any_default(self):
        def func(a=1, b="x", c=None): ...

        assert drift("def f(a=..., b=..., c=...): ...", func) == []

    def test_ellipsis_still_needs_a_default(self):
        def func(a): ...

        assert drift("def f(a=...): ...", func) == [
            "`a` has no default, the stub's defaults to `...`"
        ]

    def test_ellipsis_text_in_the_mock_is_not_special(self):
        def func(a=...): ...

        assert drift("def f(a=1): ...", func) == [
            "`a` defaults to `Ellipsis`, the stub's to `1`"
        ]

    def test_dotted_name_is_resolved_through_sys_modules(self):
        def func(level=logging.INFO): ...

        assert drift("def f(level=logging.INFO): ...", func) == []

    def test_dotted_name_that_differs(self):
        def func(level=logging.DEBUG): ...

        assert drift("def f(level=logging.INFO): ...", func) == [
            "`level` defaults to `10`, the stub's to `logging.INFO`"
        ]

    def test_dotted_name_with_several_attributes(self):
        def func(a=os.sep): ...

        assert drift("def f(a=os.path.sep): ...", func) == []

    def test_dotted_name_whose_attribute_does_not_exist(self):
        def func(a=20): ...

        assert drift("def f(a=logging.NOPE): ...", func) == [
            "`a` defaults to `20`, the stub's to `logging.NOPE`"
        ]

    def test_dotted_name_whose_module_is_not_imported(self):
        def func(a=20): ...

        assert drift("def f(a=not_imported_module.INFO): ...", func) == [
            "`a` defaults to `20`, the stub's to `not_imported_module.INFO`"
        ]

    def test_unresolvable_names_fall_back_to_text(self):
        stub_param = (p("a", default="not_imported_module.X"),)

        assert compare(stub_param, stub_param) == []

    def test_non_literal_expression_falls_back_to_text(self):
        same = compare((p("a", default="make()"),), (p("a", default="make()"),))
        other = compare((p("a", default="make()"),), (p("a", default="1"),))

        assert same == []
        assert other == ["`a` defaults to `1`, the stub's to `make()`"]

    def test_literal_syntax_error_falls_back_to_text(self):
        assert compare((p("a", default="a b"),), (p("a", default="a b"),)) == []
        assert compare((p("a", default="a b"),), (p("a", default="c d"),)) == [
            "`a` defaults to `c d`, the stub's to `a b`"
        ]

    def test_default_on_a_keyword_only_parameter(self):
        def func(*, a=1): ...

        assert drift("def f(*, a=2): ...", func) == [
            "`a` defaults to `1`, the stub's to `2`"
        ]
