import pytest

from pytest_indigo import IndigoMock
from pytest_indigo.audit.resolve import Status, classify_function
from pytest_indigo.decorators import (
    IMPLEMENTED,
    MIN_API_ATTRIBUTE,
    NOT_IMPLEMENTED,
    PARTIAL,
    STATUS_ATTRIBUTE,
    api_version_at_least,
    does_nothing,
    min_api_version,
    not_implemented,
    partially_implemented,
)
from pytest_indigo.exceptions import ApiVersionException, NotImplementedException
from pytest_indigo.warnings import PartiallyImplementedWarning


# MARK: partially_implemented()
class TestPartiallyImplemented:
    def test_returns_result(self):
        @partially_implemented()
        def func(a, b=0):
            return a + b

        with pytest.warns(PartiallyImplementedWarning):
            assert func(1, b=2) == 3

    def test_message_with_notes(self):
        @partially_implemented("Some notes.")
        def func():
            pass

        with pytest.warns(
            PartiallyImplementedWarning,
            match=r"^tests\.test_decorators\.func has only been partially implemented by pytest-indigo! Some notes\.$",
        ):
            func()

    def test_message_without_notes(self):
        @partially_implemented()
        def func():
            pass

        with pytest.warns(
            PartiallyImplementedWarning,
            match=r"^tests\.test_decorators\.func has only been partially implemented by pytest-indigo!$",
        ):
            func()

    def test_strips_package_prefix(self, indigo: IndigoMock):
        with pytest.warns(
            PartiallyImplementedWarning, match=r"^indigo\.server\.getPluginList "
        ):
            indigo.server.getPluginList()

    def test_warning_points_at_caller(self):
        @partially_implemented()
        def func():
            pass

        with pytest.warns(PartiallyImplementedWarning) as record:
            func()

        assert record[0].filename == __file__

    def test_preserves_metadata(self):
        @partially_implemented()
        def func():
            """Docstring."""

        assert func.__name__ == "func"
        assert func.__doc__ == "Docstring."

    def test_sets_status_attribute(self):
        @partially_implemented()
        def func():
            pass

        assert STATUS_ATTRIBUTE == "__pytest_indigo_status__"
        assert getattr(func, STATUS_ATTRIBUTE) == PARTIAL == "partial"

    def test_status_attribute_survives_outer_wraps(self):
        @min_api_version("2.4")
        @partially_implemented()
        def func():
            pass

        assert getattr(func, STATUS_ATTRIBUTE) == PARTIAL


# MARK: not_implemented()
class TestDoesNothing:
    def test_returns_the_function_itself(self):
        def func():
            """Docstring."""

        assert does_nothing(func) is func
        assert func() is None

    def test_sets_status_attribute(self):
        @does_nothing
        def func(): ...

        assert getattr(func, STATUS_ATTRIBUTE) == IMPLEMENTED == "implemented"


class TestNotImplemented:
    def test_raises(self):
        @not_implemented
        def func():
            return "result"

        with pytest.raises(
            NotImplementedException,
            match=r"^tests\.test_decorators\.func has not been implemented by pytest-indigo!$",
        ):
            func()

    def test_does_not_call_function(self):
        calls = []

        @not_implemented
        def func():
            calls.append(True)

        with pytest.raises(NotImplementedException):
            func()

        assert calls == []

    def test_accepts_any_arguments(self):
        @not_implemented
        def func(a):
            pass

        with pytest.raises(NotImplementedException):
            func(1, 2, key="value")

    def test_preserves_metadata(self):
        @not_implemented
        def func():
            """Docstring."""

        assert func.__name__ == "func"
        assert func.__doc__ == "Docstring."

    def test_sets_status_attribute(self):
        @not_implemented
        def func():
            pass

        assert getattr(func, STATUS_ATTRIBUTE) == NOT_IMPLEMENTED == "not_implemented"

    def test_status_attribute_survives_outer_wraps(self):
        @min_api_version("2.4")
        @not_implemented
        def func():
            pass

        assert getattr(func, STATUS_ATTRIBUTE) == NOT_IMPLEMENTED


# MARK: min_api_version()
class TestMinApiVersion:
    @pytest.mark.parametrize(
        ("indigo_api_version", "min_version"),
        [
            pytest.param("2.4", "2.4", id="equal"),
            pytest.param("3", "2.4", id="newer-major"),
            pytest.param("2.5", "2.4", id="newer-minor"),
            pytest.param("3.0.1", "3", id="newer-patch"),
            pytest.param("3", "3.0.0", id="optional-minor-and-patch"),
        ],
    )
    def test_supported(self, indigo: IndigoMock, min_version):
        @min_api_version(min_version)
        def func(a, b=0):
            return a + b

        assert func(1, b=2) == 3

    @pytest.mark.parametrize(
        ("indigo_api_version", "min_version"),
        [
            pytest.param("1.8", "2.4", id="older-major"),
            pytest.param("2.3", "2.4", id="older-minor"),
            pytest.param("3", "3.0.1", id="older-patch"),
        ],
    )
    def test_unsupported(self, indigo: IndigoMock, indigo_api_version, min_version):
        @min_api_version(min_version)
        def func():
            pass

        with pytest.raises(
            ApiVersionException,
            match=(
                rf"^The plugin is using api version {indigo_api_version}, "
                rf"but tests\.test_decorators\.func is only present in {min_version} and newer!$"
            ),
        ):
            func()

    @pytest.mark.parametrize("indigo_api_version", ["1.8"])
    def test_does_not_call_function_when_unsupported(self, indigo: IndigoMock):
        calls = []

        @min_api_version("2.4")
        def func():
            calls.append(True)

        with pytest.raises(ApiVersionException):
            func()

        assert calls == []

    def test_preserves_metadata(self):
        @min_api_version("2.4")
        def func():
            """Docstring."""

        assert func.__name__ == "func"
        assert func.__doc__ == "Docstring."

    def test_does_not_set_status_attribute(self):
        @min_api_version("2.4")
        def func():
            pass

        assert not hasattr(func, STATUS_ATTRIBUTE)

    def test_sets_min_api_attribute(self):
        @min_api_version("2.4")
        def func():
            pass

        assert getattr(func, MIN_API_ATTRIBUTE) == {"function": "2.4", "params": {}}


# MARK: api_version_at_least()
class TestApiVersionAtLeast:
    @pytest.mark.parametrize(
        ("indigo_api_version", "version", "expected"),
        [
            ("3.6", "3.7", False),
            ("3.7", "3.7", True),
            ("3.8", "3.7", True),
            ("3", "3.0.1", False),
            ("4", "3.7", True),
        ],
    )
    def test_compares(self, indigo: IndigoMock, version, expected):
        assert api_version_at_least(version) is expected


# MARK: min_api_version(params=)
class TestMinApiVersionParams:
    @staticmethod
    def make():
        calls = []

        @min_api_version("3.7", params=["event_data"])
        def execute(elem, event_data=None, other=None):
            calls.append((elem, event_data, other))
            return "ok"

        return execute, calls

    @pytest.mark.parametrize("indigo_api_version", ["3.6", "3.7", "3.8"])
    def test_function_available_on_every_version(self, indigo: IndigoMock):
        execute, calls = self.make()

        assert execute(1) == "ok"
        assert execute(1, other=2) == "ok"
        assert calls == [(1, None, None), (1, None, 2)]

    @pytest.mark.parametrize("indigo_api_version", ["3.7", "3.8", "4"])
    @pytest.mark.parametrize("by_keyword", [True, False])
    def test_param_allowed_from_its_version(self, indigo: IndigoMock, by_keyword):
        execute, calls = self.make()

        assert (
            execute(1, event_data={"a": 1}) if by_keyword else execute(1, {"a": 1})
        ) == "ok"
        assert calls == [(1, {"a": 1}, None)]

    @pytest.mark.parametrize("indigo_api_version", ["2.4", "3.6"])
    @pytest.mark.parametrize("call", ["keyword", "positional", "default-value"])
    def test_param_refused_on_older_version(
        self, indigo: IndigoMock, indigo_api_version, call
    ):
        execute, calls = self.make()

        with pytest.raises(
            ApiVersionException,
            match=(
                rf"^The plugin is using api version {indigo_api_version}, but the "
                r"event_data parameter of tests\.test_decorators\.execute "
                r"is only present in 3\.7 and newer!$"
            ),
        ):
            if call == "keyword":
                execute(1, event_data={})
            elif call == "positional":
                execute(1, {})
            else:
                execute(1, event_data=None)

        assert calls == []

    @pytest.mark.parametrize("indigo_api_version", ["3.6"])
    def test_bad_call_raises_the_usual_type_error(self, indigo: IndigoMock):
        execute, _ = self.make()

        with pytest.raises(TypeError, match="unexpected keyword argument"):
            execute(1, nope=2)

    def test_unknown_parameter(self):
        with pytest.raises(ValueError, match=r"has no parameter named 'nope'"):

            @min_api_version("3.7", params=["nope"])
            def func(a): ...

    def test_variadic_parameter(self):
        with pytest.raises(ValueError, match=r"has no parameter named 'kwargs'"):

            @min_api_version("3.7", params=["kwargs"])
            def func(**kwargs): ...

    def test_sets_min_api_attribute(self):
        execute, _ = self.make()

        assert getattr(execute, MIN_API_ATTRIBUTE) == {
            "function": None,
            "params": {"event_data": "3.7"},
        }

    def test_stacked_for_parameters_from_different_versions(self, indigo: IndigoMock):
        @min_api_version("3.7", params=["b"])
        @min_api_version("3.2", params=["a"])
        def func(x, a=None, b=None):
            return (x, a, b)

        assert getattr(func, MIN_API_ATTRIBUTE) == {
            "function": None,
            "params": {"a": "3.2", "b": "3.7"},
        }

        indigo.server._api_version = "3.1"
        for kwargs in ({"a": 1}, {"b": 1}):
            with pytest.raises(ApiVersionException):
                func(0, **kwargs)

        indigo.server._api_version = "3.2"
        assert func(0, a=1) == (0, 1, None)
        with pytest.raises(ApiVersionException, match="b parameter"):
            func(0, a=1, b=2)

        indigo.server._api_version = "3.7"
        assert func(0, a=1, b=2) == (0, 1, 2)

    def test_stacked_layers_do_not_share_metadata(self):
        @min_api_version("3.2", params=["a"])
        def inner(x, a=None, b=None): ...

        outer = min_api_version("3.7", params=["b"])(inner)

        assert getattr(inner, MIN_API_ATTRIBUTE)["params"] == {"a": "3.2"}
        assert getattr(outer, MIN_API_ATTRIBUTE)["params"] == {"a": "3.2", "b": "3.7"}

    def test_combined_with_whole_function_gate(self, indigo: IndigoMock):
        @min_api_version("3.7", params=["b"])
        @min_api_version("3.0")
        def func(a, b=None):
            return (a, b)

        assert getattr(func, MIN_API_ATTRIBUTE) == {
            "function": "3.0",
            "params": {"b": "3.7"},
        }

        indigo.server._api_version = "2.9"
        with pytest.raises(ApiVersionException, match="only present in 3.0"):
            func(1)

        indigo.server._api_version = "3.0"
        assert func(1) == (1, None)
        with pytest.raises(ApiVersionException, match="b parameter"):
            func(1, b=2)

    def test_params_are_copied(self, indigo: IndigoMock):
        names = ["b"]

        @min_api_version("3.7", params=names)
        def func(a, b=None): ...

        names.clear()
        indigo.server._api_version = "3.6"
        with pytest.raises(ApiVersionException):
            func(1, b=2)

    @pytest.mark.parametrize("order", ["status-inside", "status-outside"])
    @pytest.mark.parametrize(
        ("status", "expected"),
        [
            (not_implemented, Status.NOT_IMPLEMENTED),
            (partially_implemented(), Status.PARTIAL),
            (does_nothing, Status.IMPLEMENTED),
        ],
    )
    def test_status_survives_in_either_order(self, order, status, expected):
        def func(a, b=None): ...

        if order == "status-inside":
            func = min_api_version("3.7", params=["b"])(status(func))
        else:
            func = status(min_api_version("3.7", params=["b"])(func))

        assert classify_function(func) == expected
        assert getattr(func, MIN_API_ATTRIBUTE)["params"] == {"b": "3.7"}

    def test_status_survives_every_stacked_layer(self):
        @min_api_version("3.7", params=["b"])
        @min_api_version("3.2", params=["a"])
        @not_implemented
        def func(a=None, b=None): ...

        assert classify_function(func) == Status.NOT_IMPLEMENTED

    def test_empty_function_is_still_empty(self):
        @min_api_version("3.7", params=["b"])
        def func(a, b=None): ...

        assert classify_function(func) == Status.EMPTY


# MARK: min_api_version() on properties
class TestMinApiVersionProperty:
    @pytest.mark.parametrize(
        ("indigo_api_version", "allowed"), [("3.6", False), ("3.7", True)]
    )
    def test_under_property(self, indigo: IndigoMock, allowed):
        class Thing:
            @property
            @min_api_version("3.7")
            def new(self):
                return 5

        if allowed:
            assert Thing().new == 5
        else:
            with pytest.raises(ApiVersionException, match="only present in 3.7"):
                _ = Thing().new

    def test_under_property_sets_attribute_on_fget(self):
        class Thing:
            @property
            @min_api_version("3.7")
            def new(self):
                return 5

        assert getattr(Thing.new.fget, MIN_API_ATTRIBUTE) == {
            "function": "3.7",
            "params": {},
        }

    @pytest.mark.parametrize(
        ("indigo_api_version", "allowed"), [("3.6", False), ("3.7", True)]
    )
    def test_on_property_object(self, indigo: IndigoMock, allowed):
        class Both:
            _value = 1

            def _get(self):
                return self._value

            def _set(self, value):
                self._value = value

            def _del(self):
                self._value = None

            new = min_api_version("3.7")(property(_get, _set, _del, "Docstring."))

        thing = Both()
        assert Both.new.__doc__ == "Docstring."
        assert isinstance(Both.new, property)
        assert getattr(Both.new.fget, MIN_API_ATTRIBUTE)["function"] == "3.7"

        if allowed:
            thing.new = 2
            assert thing.new == 2
            del thing.new
            assert thing._value is None
        else:
            with pytest.raises(ApiVersionException):
                _ = thing.new
            with pytest.raises(ApiVersionException):
                thing.new = 2
            with pytest.raises(ApiVersionException):
                del thing.new

    def test_on_read_only_property_object(self, indigo: IndigoMock):
        class Thing:
            new = min_api_version("3.7")(property(lambda self: 1))

        assert Thing.new.fset is None
        assert Thing.new.fdel is None

    def test_status_visible_through_property_object(self):
        class Thing:
            @min_api_version("3.7")
            @property
            @not_implemented
            def new(self): ...

        assert classify_function(Thing.new.fget) == Status.NOT_IMPLEMENTED


# MARK: min_api_version() on classes
class TestMinApiVersionClass:
    @staticmethod
    def make():
        @min_api_version("2.6")
        class Encoder(dict):
            def __init__(self, value=0):
                super().__init__()
                self.value = value

        return Encoder

    @pytest.mark.parametrize("indigo_api_version", ["2.5"])
    def test_refused_on_older_version(self, indigo: IndigoMock):
        Encoder = self.make()

        with pytest.raises(
            ApiVersionException,
            match=r"^The plugin is using api version 2\.5, but tests\.test_decorators\.Encoder "
            r"is only present in 2\.6 and newer!$",
        ):
            Encoder()

    @pytest.mark.parametrize("indigo_api_version", ["2.6", "3"])
    def test_allowed_from_its_version(self, indigo: IndigoMock):
        assert self.make()(value=4).value == 4

    @pytest.mark.parametrize("indigo_api_version", ["2.5"])
    def test_subclass_is_gated_too(self, indigo: IndigoMock):
        class Sub(self.make()): ...

        with pytest.raises(ApiVersionException):
            Sub()

    def test_returns_the_class_and_sets_attribute_on_it(self):
        Encoder = self.make()

        assert isinstance(Encoder, type)
        assert vars(Encoder)[MIN_API_ATTRIBUTE] == {"function": "2.6", "params": {}}

    def test_params_are_refused(self):
        with pytest.raises(ValueError, match="is a class, which can't gate"):
            min_api_version("2.6", params=["a"])(type("Thing", (), {}))
