import inspect
import warnings
from functools import wraps

from semver import Version

from pytest_indigo.exceptions import ApiVersionException, NotImplementedException
from pytest_indigo.warnings import PartiallyImplementedWarning

STATUS_ATTRIBUTE = "__pytest_indigo_status__"
"""Attribute the decorators set on their wrappers, so the coverage audit can read a member's status."""

MIN_API_ATTRIBUTE = "__pytest_indigo_min_api__"
"""Attribute @min_api_version sets, mapping the function and its parameters to the version that added them."""

NOT_IMPLEMENTED = "not_implemented"
PARTIAL = "partial"
IMPLEMENTED = "implemented"


def does_nothing(f):
    """
    Mark a member that does nothing on purpose, because it does nothing in Indigo either, such as a callback a plugin
    overrides. The coverage audit then counts it as implemented instead of empty.
    """
    setattr(f, STATUS_ATTRIBUTE, IMPLEMENTED)
    return f


def partially_implemented(notes: str = ""):
    def _decorator(f):
        @wraps(f)
        def wrapper(*args, **kwds):
            message = (
                f"{f.__module__.removeprefix('pytest_indigo.')}.{f.__name__} "
                "has only been partially implemented by pytest-indigo! "
                f"{notes}"
            ).strip()

            warnings.warn(
                message=message,
                category=PartiallyImplementedWarning,
                stacklevel=2,
            )
            return f(*args, **kwds)

        setattr(wrapper, STATUS_ATTRIBUTE, PARTIAL)
        return wrapper

    return _decorator


def not_implemented(f):
    @wraps(f)
    def wrapper(*args, **kwds):
        raise NotImplementedException(
            f"{f.__module__.removeprefix('pytest_indigo.')}.{f.__name__} "
            "has not been implemented by pytest-indigo!"
        )

    setattr(wrapper, STATUS_ATTRIBUTE, NOT_IMPLEMENTED)
    return wrapper


def api_version_at_least(version: str) -> bool:
    """True when the plugin's api version (``indigo.server.apiVersion``) is ``version`` or newer."""
    from pytest_indigo import indigo_mock as indigo

    return Version.parse(
        indigo.server.apiVersion, optional_minor_and_patch=True
    ) >= Version.parse(version, optional_minor_and_patch=True)


def min_api_version(version: str, params: list[str] | None = None):
    """
    Enforce the minimum api version required for a function, or for some of its parameters.

    Without ``params`` the whole function is gated. With ``params`` the function stays available on every version,
    and passing any of the named parameters, by keyword or by position, on an older version raises
    ``ApiVersionException``. The decorator can be stacked, for parameters added in different versions.

    It also works on properties, either under ``@property`` or on the property object itself, where it gates each
    accessor.

    The versions are recorded in ``__pytest_indigo_min_api__``, as
    ``{"function": "2.4" or None, "params": {"name": "3.7"}}``, for the coverage audit.
    """
    if params is not None:
        params = list(params)

    def _decorator(f):
        if isinstance(f, property):
            return property(
                *(
                    None if accessor is None else _decorator(accessor)
                    for accessor in (f.fget, f.fset, f.fdel)
                ),
                doc=f.__doc__,
            )

        name = f"{f.__module__.removeprefix('pytest_indigo.')}.{f.__name__}"
        signature = inspect.signature(f) if params else None
        for param in params or []:
            if param not in signature.parameters or signature.parameters[
                param
            ].kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                raise ValueError(f"{name} has no parameter named {param!r} to gate")

        @wraps(f)
        def wrapper(*args, **kwargs):
            from pytest_indigo import indigo_mock as indigo

            if params is None:
                if not api_version_at_least(version):
                    raise ApiVersionException(
                        f"The plugin is using api version {indigo.server.apiVersion}, "
                        f"but {name} is only present in {version} and newer!"
                    )
            elif not api_version_at_least(version):
                try:
                    passed = signature.bind_partial(*args, **kwargs).arguments
                except TypeError:
                    # A bad call: let the function itself raise the usual TypeError
                    passed = {}

                for param in params:
                    if param in passed:
                        raise ApiVersionException(
                            f"The plugin is using api version {indigo.server.apiVersion}, "
                            f"but the {param} parameter of {name} "
                            f"is only present in {version} and newer!"
                        )

            return f(*args, **kwargs)

        # functools.wraps copies __dict__ by reference, so build a new dict instead of changing the inner one
        previous = getattr(f, MIN_API_ATTRIBUTE, None) or {
            "function": None,
            "params": {},
        }
        setattr(
            wrapper,
            MIN_API_ATTRIBUTE,
            {
                "function": version if params is None else previous["function"],
                "params": {
                    **previous["params"],
                    **dict.fromkeys(params or [], version),
                },
            },
        )
        return wrapper

    return _decorator
