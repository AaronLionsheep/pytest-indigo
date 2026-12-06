"""Compare a stub method's parameters with the mock's: names, order, kinds and defaults."""

import ast
import inspect
import sys
from dataclasses import dataclass
from enum import StrEnum
from typing import Any


class ParamKind(StrEnum):
    POSITIONAL_ONLY = "positional-only"
    POSITIONAL_OR_KEYWORD = "positional or keyword"
    VAR_POSITIONAL = "*args"
    KEYWORD_ONLY = "keyword-only"
    VAR_KEYWORD = "**kwargs"


@dataclass(frozen=True)
class Param:
    name: str
    kind: ParamKind
    default: str | None = None
    """The default as source text, for example ``None`` or ``''``. ``None`` when there's no default."""


SELF_NAMES = ("self", "cls")

UNSPECIFIED = "..."
"""A stub default of ``...`` only says that there is a default."""


def stub_params(node: ast.FunctionDef | ast.AsyncFunctionDef) -> tuple[Param, ...]:
    """A stub function's parameters, in order."""
    args = node.args
    positional = [*args.posonlyargs, *args.args]
    # Defaults belong to the last positional parameters
    defaults: list[ast.expr | None] = [None] * (len(positional) - len(args.defaults))
    defaults += args.defaults

    params = []
    for index, (arg, default) in enumerate(zip(positional, defaults, strict=True)):
        kind = (
            ParamKind.POSITIONAL_ONLY
            if index < len(args.posonlyargs)
            else ParamKind.POSITIONAL_OR_KEYWORD
        )
        params.append(Param(arg.arg, kind, _source(default)))
    if args.vararg:
        params.append(Param(args.vararg.arg, ParamKind.VAR_POSITIONAL))
    for arg, default in zip(args.kwonlyargs, args.kw_defaults, strict=True):
        params.append(Param(arg.arg, ParamKind.KEYWORD_ONLY, _source(default)))
    if args.kwarg:
        params.append(Param(args.kwarg.arg, ParamKind.VAR_KEYWORD))

    return tuple(params)


def runtime_params(function: Any) -> tuple[Param, ...] | None:
    """
    A mock function's parameters, in order, or ``None`` when Python can't tell (a method implemented in C).

    ``inspect.signature`` follows ``__wrapped__``, so decorators such as ``@not_implemented`` are seen through.
    """
    try:
        signature = inspect.signature(function)
    except (TypeError, ValueError):
        return None

    return tuple(
        Param(
            parameter.name,
            _KINDS[parameter.kind],
            None
            if parameter.default is inspect.Parameter.empty
            else repr(parameter.default),
        )
        for parameter in signature.parameters.values()
    )


_KINDS = {
    inspect.Parameter.POSITIONAL_ONLY: ParamKind.POSITIONAL_ONLY,
    inspect.Parameter.POSITIONAL_OR_KEYWORD: ParamKind.POSITIONAL_OR_KEYWORD,
    inspect.Parameter.VAR_POSITIONAL: ParamKind.VAR_POSITIONAL,
    inspect.Parameter.KEYWORD_ONLY: ParamKind.KEYWORD_ONLY,
    inspect.Parameter.VAR_KEYWORD: ParamKind.VAR_KEYWORD,
}


def compare(stub: tuple[Param, ...], runtime: tuple[Param, ...]) -> list[str]:
    """
    How the mock's parameters differ from the stub's, as sentences. Empty when they match.

    A leading ``self`` or ``cls`` is ignored on both sides, so a module function in the stubs can be a method of the
    mock module. Defaults are compared as values when both are literals, and a stub default of ``...`` only requires
    that the mock has a default.
    """
    stub, runtime = _without_self(stub), _without_self(runtime)
    by_name = {param.name: param for param in runtime}
    stub_names = {param.name for param in stub}

    drift = []
    for param in stub:
        found = by_name.get(param.name)
        if found is None:
            drift.append(f"missing `{_display(param)}`")
            continue
        if found.kind is not param.kind:
            drift.append(
                f"`{param.name}` is {found.kind.value}, the stub's is {param.kind.value}"
            )
        drift += _default_drift(param, found)

    drift += [
        f"extra `{_display(param)}`"
        for param in runtime
        if param.name not in stub_names
    ]

    shared = [param.name for param in stub if param.name in by_name]
    runtime_order = [param.name for param in runtime if param.name in stub_names]
    if shared != runtime_order:
        drift.append(
            f"order is {_names(runtime_order)}, the stub's is {_names(shared)}"
        )

    return drift


def _default_drift(stub: Param, runtime: Param) -> list[str]:
    if stub.default is None and runtime.default is None:
        return []
    if stub.default is None:
        return [
            f"`{stub.name}` defaults to `{runtime.default}`, the stub's has no default"
        ]
    if runtime.default is None:
        return [
            f"`{stub.name}` has no default, the stub's defaults to `{stub.default}`"
        ]
    if stub.default == UNSPECIFIED or _same_value(stub.default, runtime.default):
        return []
    return [
        f"`{stub.name}` defaults to `{runtime.default}`, the stub's to `{stub.default}`"
    ]


def _same_value(stub: str, runtime: str) -> bool:
    """Compare defaults as values when both can be evaluated, otherwise as text."""
    stub_value, runtime_value = _value(stub), _value(runtime)
    if stub_value is _UNKNOWN or runtime_value is _UNKNOWN:
        return stub == runtime
    return stub_value == runtime_value


_UNKNOWN = object()


def _value(source: str) -> Any:
    """
    The value of a default: a literal such as ``''``, or a dotted name in a module that is already imported, such as
    ``logging.INFO``. Nothing is imported, and anything else is ``_UNKNOWN``.
    """
    try:
        return ast.literal_eval(source)
    except (ValueError, SyntaxError):
        pass

    module, *attributes = source.split(".")
    value = sys.modules.get(module, _UNKNOWN)
    for attribute in attributes:
        value = getattr(value, attribute, _UNKNOWN)
    return value


def _without_self(params: tuple[Param, ...]) -> tuple[Param, ...]:
    if params and params[0].name in SELF_NAMES:
        return params[1:]
    return params


def _display(param: Param) -> str:
    if param.kind is ParamKind.VAR_POSITIONAL:
        return f"*{param.name}"
    if param.kind is ParamKind.VAR_KEYWORD:
        return f"**{param.name}"
    return param.name


def _names(names: list[str]) -> str:
    return "(" + ", ".join(names) + ")"


def _source(node: ast.expr | None) -> str | None:
    return None if node is None else ast.unparse(node)
