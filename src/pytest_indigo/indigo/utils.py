from __future__ import annotations

import json
import pathlib
from enum import Enum
from typing import Any, Final

from pytest_indigo.decorators import min_api_version, not_implemented
from pytest_indigo.indigo.collections import Dict
from pytest_indigo.indigo.control_page.models import ControlPage


@min_api_version("2.6")
class JSONDateEncoder(json.JSONEncoder):
    """JSON encoder that converts datetime/date to ISO strings and NaN to None.
    Also converts Indigo constant objects to their full specifier string
    (e.g. 'indigo.kFanMode.Auto').
    """

    @not_implemented
    def default(self, obj: object) -> object:
        """Not implemented by pytest-indigo: json.JSONEncoder's would run instead."""


class ValidationError(Exception):
    """Exception for field-level validation failures.

    Contains an optional error_dict mapping field names to error message(s),
    and an optional error_state_str for device-state errors.
    """

    @not_implemented
    def __init__(
        self,
        message: str,
        error_state_str: str | None = None,
        error_dict: dict | None = None,
    ) -> None:
        """Not implemented by pytest-indigo: Exception's would run instead."""

    @property
    @not_implemented
    def error_message(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def error_state_str(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def error_dict(self) -> dict:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def add_error(self, key: str, description: str | list) -> None:
        """Add one or more error messages for *key* to error_dict."""

    @not_implemented
    def remove_error(self, key: str) -> str | list | None:
        """Remove all error messages for *key* from error_dict and return them."""

    @not_implemented
    def raise_if_errors(self) -> None:
        """Raise self if error_dict is non-empty or error_state_str is set."""

    @not_implemented
    def __iter__(self):
        """Not implemented by pytest-indigo."""


class Size:
    """Width/height pair."""

    @property
    @not_implemented
    def width(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def height(self) -> int:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def __init__(self, width: int, height: int) -> None:
        """Not implemented by pytest-indigo."""


class Point:
    """X/Y coordinate pair."""

    @property
    @not_implemented
    def x(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def y(self) -> int:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def __init__(self, x: int, y: int) -> None:
        """Not implemented by pytest-indigo."""


class RGBColor:
    """RGB colour represented as two-character hex strings per channel.

    Construct with either a 6-character hex string or explicit r/g/b hex pairs.
    """

    @property
    @not_implemented
    def red(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def green(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def blue(self) -> str:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def __init__(
        self,
        hex_str: str | None = None,
        red: str | None = None,
        green: str | None = None,
        blue: str | None = None,
    ) -> None:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def __str__(self) -> str:
        """Not implemented by pytest-indigo."""


class ControlPageBaseEnum(Enum):
    """Base enum whose __str__ returns 'indigo.utils.<Class>.<member>'."""

    def __str__(self) -> str:
        return f"indigo.utils.{type(self).__name__}.{self.name}"


class CaptionPlacementEnum(ControlPageBaseEnum):
    """Where a control page element's caption goes. Values from Indigo's utils.py."""

    CENTER_ABOVE_IMAGE = 0
    CENTER_ON_IMAGE = 1
    CENTER_BELOW_IMAGE = 2
    LEFT_OF_IMAGE = 4
    RIGHT_OF_IMAGE = 5


class PageElementTypeEnum(ControlPageBaseEnum):
    """The type of a control page element. Values from Indigo's utils.py."""

    NONE = 0
    DEVICE_CONTROL = 1
    VARIABLE_CONTROL = 2
    VIDEO_CONTROL = 3
    ACTION_GROUP_CONTROL = 4
    CONTROL_PAGE_CONTROL = 5
    FOLDER_FILTER_CONTROL = 80
    IMAGE_TEXT_CONTROL = 100
    REFRESHING_IMAGE_CONTROL = 101
    SERVER_STATUS_CONTROL = 200
    SERVER_ICON_CONTROL = 201


class TextAlignmentTypeEnum(ControlPageBaseEnum):
    """How a control page element's text is aligned. Values from Indigo's utils.py."""

    LEFT = 0
    RIGHT = 1
    CENTER = 2


class FontTypeEnum(ControlPageBaseEnum):
    """A control page element's font. Values from Indigo's utils.py."""

    ARIAL = 0
    ARIAL_BLACK = 1
    VERDANA = 2
    IMPACT = 3
    LATO_LIGHT = 20
    LATO_LIGHT_ITALIC = 21
    LATO_MEDIUM = 22
    LATO_MEDIUM_ITALIC = 23
    LATO_HEAVY = 24
    LATO_HEAVY_ITALIC = 25
    GEORGIA = 100
    TIMES_NEW_ROMAN = 101
    COURIER_NEW = 200
    MONOCO_NEW = 201
    COMIC_SANS = 300

    @property
    @not_implemented
    def as_css_string(self) -> str:
        """Return the CSS font-family string for this font."""


class ClientActionTypeEnum(Enum):
    """What a control page element does when clicked. Values from Indigo's utils.py."""

    NONE = 0
    POPUP_CONTROLS = 1014
    LINK_TO_CONTROL_PAGE_NAVIGATE = 1015
    EXTERNAL_URL = 1016
    CONTROL_PAGE_REPLACE = 1017
    PREVIOUS_PAGE = 1018
    CONTROL_PAGE_LIST = 1019


class ServerActionClassEnum(Enum):
    """The class of a server action. Values from Indigo's utils.py."""

    BASE = 0
    CONTROL_DEVICES = 1
    CONTROL_SPRINKLER = 2
    CONTROL_THERMOSTAT = 3
    CONTROL_IO = 4
    CONTROL_IR = 5
    CONTROL_VIDEO = 6
    CONTROL_SPEED_CONTROL = 7
    CONTROL_SENSOR = 8
    CONTROL_GENERAL = 9
    EXECUTE_GROUP = 100
    EXECUTE_SCRIPT = 101
    EXECUTE_SCENE = 102
    ENABLE_DISABLE = 200
    MODIFY_VARIABLE = 201
    REMOVE_DELAYED_ACTIONS = 202
    SEND_EMAIL = 300
    RESET_INTERFACE_CONN = 301
    PLUGIN = 999
    IS_MULTIPLE = 9999


class PageElement:
    """A single element (widget) on an Indigo control page."""

    @property
    @not_implemented
    def element_type(self) -> PageElementTypeEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def position(self) -> Point:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def size(self) -> Size:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_name(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_placement(self) -> CaptionPlacementEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_font_type(self) -> FontTypeEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_font_color(self) -> RGBColor:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_font_size(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_current_size(self) -> Size:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_wraps(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def caption_pos_style(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def show_state_image(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def show_state_text(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def state_text_alignment(self) -> TextAlignmentTypeEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def state_text_font(self) -> FontTypeEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def state_text_font_color(self) -> RGBColor:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def state_text_font_size(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def image_filename(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def image_file_url(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def image_filename_needs_resolver(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def image_refresh_duration(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def target_elem_id(self) -> int | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def target_elem_name(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def target_elem_sub_key(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def value_long(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def value_raw(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def control_index(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def client_action_type(self) -> ClientActionTypeEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def server_action_class(self) -> ServerActionClassEnum:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def action_link_target(self) -> int | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def action_link_target_id(self) -> int | None:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def action_link_opens_new_window(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def action_link_href_target(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def popup_control_path(self) -> str | None:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def __init__(self, raw_pe: Dict, base_image_path: str | pathlib.Path) -> None:
        """Not implemented by pytest-indigo."""


class DetailControlPage:
    """An indigo.ControlPage enriched with full layout details (page elements)."""

    @property
    @not_implemented
    def id(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def name(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def description(self) -> str:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def folder_id(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def hide_tab_bar(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def remote_display(self) -> bool:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def background_image(self) -> object:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def background_color(self) -> RGBColor:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def size(self) -> Size:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def change_count(self) -> int:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def global_props(self) -> Dict:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def plugin_props(self) -> Dict:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def shared_props(self) -> Dict:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def page_element_list(self) -> list[PageElement]:
        """Not implemented by pytest-indigo."""

    @property
    @not_implemented
    def page_element_errors(self) -> list[Exception]:
        """Not implemented by pytest-indigo."""

    @not_implemented
    def __init__(
        self,
        base_image_path: str | pathlib.Path,
        cp_id: int | str | None = None,
        cp_instance: ControlPage | None = None,
    ) -> None:
        """Not implemented by pytest-indigo."""


IndigoJSONEncoder = JSONDateEncoder


@not_implemented
def is_int(value: Any) -> bool:
    """Return True if *value* is an integer or can be cast to one."""


@not_implemented
def str_to_bool(val: str) -> bool:
    """Convert a string representation of truth ('yes', 'true', 'on', '1', 'open',
    'locked', …) to bool. Raises ValueError for unrecognised values."""


@not_implemented
def reverse_bool_str_value(val: str) -> str:
    """Return the opposite boolean string value (e.g. 'on' → 'off', 'yes' → 'no')."""


@min_api_version("2.6")
@not_implemented
def validate_email_address(address: str) -> bool:
    """Return True if *address* looks like a valid email address."""


@not_implemented
def image_file_exists(base_path: pathlib.Path, url_path: pathlib.Path) -> bool:
    """Return True if *base_path* / *url_path* exists on disk."""


@not_implemented
def get_image_path_simple(
    control_type: PageElementTypeEnum,
    name: str | None,
    value: Any | None,
    filename: str,
    base_image_path: str | pathlib.Path,
) -> str:
    """Return the best matching image URL path for binary (on/off) images."""


@not_implemented
def get_image_path_with_resolver(
    control_type: PageElementTypeEnum,
    name: str | None,
    value: Any | None,
    filename: str,
    base_image_path: str | pathlib.Path,
) -> str:
    """Return the best matching image URL path using multi-step resolution heuristics."""


@min_api_version("2.6")
@not_implemented
def return_static_file(
    file_path: str | list,
    status: int = 200,
    path_is_relative: bool = True,
    content_type: str | None = None,
) -> Dict:
    """Return an indigo.Dict that instructs the Indigo Web Server to stream *file_path*
    back to the HTTP caller."""


@not_implemented
def calc_getPage_flags(
    ignore_page_elems: int,
    ignore_actions: int,
    retrieve_as_list: int,
    embed_control_target_elems: int,
) -> int:
    """Compute the GetControlPage flags bitmask from individual boolean options."""


@not_implemented
def get_next_integer_step(integer: int, step: int) -> int:
    """Round *integer* to the nearest multiple of *step*."""


@not_implemented
def get_shared_module_list() -> list:
    """Return the list of shared Python modules available in the Python-includes folder."""


# ---- Constants, with values from Indigo's utils.py ----
BOOL_MAP_TRUE: dict[str, str] = {
    "y": "n",
    "yes": "no",
    "t": "f",
    "true": "false",
    "on": "off",
    "1": "0",
    "open": "closed",
    "locked": "unlocked",
}
"""Maps truthy string values to their opposite falsy strings."""

BOOL_MAP_FALSE: dict[str, str] = {v: k for k, v in BOOL_MAP_TRUE.items()}
"""Maps falsy string values to their opposite truthy strings."""

FILE_EXTENSION_MIME_MAP: Final[dict[str, str]] = {
    "gif": "image/gif",
    "jpg": "image/jpg",
    "jpeg": "image/jpg",
    "png": "image/png",
    "css": "text/css",
    "csv": "text/csv",
    "html": "text/html",
    "js": "application/javascript",
    "json": "application/json",
    "txt": "text/plain",
    "xml": "text/xml",
}
"""Maps common file extensions to MIME type strings."""

CAPTION_BUFFER_SPACE: Final[int] = 3
"""Pixel gap between a caption and its state image (must match Indigo page editor)."""

FULL_PAGE_FLAGS: Final[int] = 0x00010002
"""Pre-computed flag value for retrieving a full control page: ignore actions, embed target values."""

PAGE_STATUS_FLAGS: Final[int] = 0x00010002
"""Pre-computed flag value for retrieving control page status only. Indigo computes it the same as FULL_PAGE_FLAGS."""
