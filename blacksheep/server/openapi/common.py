"""
This module provides common classes to document APIs.

The purpose of these classes is to provide an abstraction layer on top of a specific
set of rules to document APIs. For example, it should be possible to generate both
OpenAPI Documentation v2 and v3 (currently only v3 is supported) from these types, and
potentially in the future v4, if it will be so different from v3.
"""

import inspect
import json
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from http import HTTPStatus
from typing import (
    Any,
    Callable,
    Generic,
    Mapping,
    Type,
    TypeVar,
    get_origin,
)

from essentials.json import dumps
from openapidocs.common import Format, OpenAPIElement, OpenAPIRoot, Serializer

from blacksheep.contents import ServerSentEvent
from blacksheep.messages import Request
from blacksheep.server.application import Application, ApplicationSyncEvent
from blacksheep.server.authorization import allow_anonymous
from blacksheep.server.controllers import Controller
from blacksheep.server.files.static import get_response_for_static_content
from blacksheep.server.routing import Route, Router
from blacksheep.url import join_prefix
from blacksheep.utils import truthy
from blacksheep.utils.time import utcnow

from .ui import SwaggerUIProvider, UIOptions, UIProvider

T = TypeVar("T")


class DirectSchema(OpenAPIElement):
    """
    This class is used to support ready-to-use schemas defined using dictionaries
    compatible with OpenAPI Specification.
    """

    def __init__(self, obj):
        self._obj = obj

    def __eq__(self, other):
        if not isinstance(other, DirectSchema):
            return False
        return self._obj == other._obj

    def to_obj(self):
        return self._obj


class ParameterSource(Enum):
    QUERY = "query"
    HEADER = "header"
    PATH = "path"
    COOKIE = "cookie"


@dataclass
class RequestBodyInfo:
    description: str | None = None
    examples: dict[str, Any] | None = None


@dataclass
class ParameterExample:
    value: Any
    name: str | None = None
    summary: str | None = None
    description: str | None = None


@dataclass
class ParameterInfo:
    description: str
    value_type: Type | None = None
    source: ParameterSource | None = None
    required: bool | None = None
    deprecated: bool | None = None
    allow_empty_value: bool | None = None
    example: Any | None = None
    examples: dict[str, ParameterExample] | None = None


@dataclass
class ResponseExample:
    value: Any
    name: str | None = None
    summary: str | None = None
    description: str | None = None


@dataclass
class ContentInfo:
    type: Type[Any] | None = None
    examples: list[ResponseExample | Any] | None = None
    content_type: str = "application/json"
    item_type: Type[Any] | None = None
    events: dict[str, Type[Any]] | None = None

    def __post_init__(self):
        item_type = get_origin(self.item_type) or self.item_type
        is_event = isinstance(item_type, type) and issubclass(
            item_type, ServerSentEvent
        )
        if (self.events or is_event) and self.content_type == "application/json":
            self.content_type = "text/event-stream"


@dataclass
class HeaderInfo:
    type: Type
    description: str | None = None
    example: Any = None


@dataclass
class ResponseInfo:
    description: str
    headers: dict[str, HeaderInfo] | None = None
    content: list[ContentInfo] | None = None


@dataclass
class SecurityInfo:
    name: str
    value: list[str]


ResponseStatusType = int | str | HTTPStatus


def response_status_to_str(value: ResponseStatusType) -> str:
    if isinstance(value, HTTPStatus):
        return str(value.value)  # type: ignore
    if isinstance(value, str):
        return value
    return str(value)


@dataclass
class ControllerDocs:
    tags: list[str] | None = None


@dataclass
class EndpointDocs:
    summary: str | None = None
    description: str | None = None
    tags: list[str] | None = None
    parameters: Mapping[str, ParameterInfo] | None = None
    request_body: RequestBodyInfo | None = None
    responses: dict[ResponseStatusType, str | ResponseInfo] | None = None
    ignored: bool | None = None
    deprecated: bool | None = None
    on_created: Callable[[Any, Any], None] | None = None
    security: list[SecurityInfo] | None = None


OpenAPIRootType = TypeVar("OpenAPIRootType", bound=OpenAPIRoot)


class OpenAPIEndpointException(Exception):
    pass


class OpenAPIEvent(ApplicationSyncEvent):
    pass


class OpenAPIEvents:
    on_operation_created: OpenAPIEvent
    on_docs_created: OpenAPIEvent
    on_paths_created: OpenAPIEvent

    def __init__(self, context) -> None:
        self.on_operation_created = OpenAPIEvent(context)
        self.on_docs_created = OpenAPIEvent(context)
        self.on_paths_created = OpenAPIEvent(context)


class DefaultSerializer(Serializer):
    """
    Default OAD serializer used by BlackSheep.
    BlackSheep generates OpenAPI Specification files containing
    reusable schemas for handled types and references to them.
    It only supports local references (references to schemas
    defined in the same specification document).
    This serializer ensures that $refs contain only allowed characters.
    """

    def __init__(self, programming_names: bool = False) -> None:
        super().__init__()
        self._use_programming_names = programming_names or truthy(
            os.environ.get("APP_OPENAPI_PROGRAMMING_NAMES", "0")
        )

    def to_obj(self, item: Any) -> Any:
        data = super().to_obj(item)
        self.sanitize_refs(data)
        self.sanitize_components_names(data)
        return data

    def sanitize_name(self, value: str) -> str:
        """
        Returns a sanitized name for a schema, replacing
        characters that are not allowed for $ref.

        https://swagger.io/docs/specification/v3_0/using-ref/
        """
        if "[" in value:
            value = self.get_type_name_for_generic(value)
        beginning, sep, name = value.rpartition("/")
        name = name.replace("~", "~0").replace("/", "~1")
        name = re.sub("[^a-zA-Z0-9-_]", "_", name)
        return beginning + sep + name

    def sanitize_components_names(self, data):
        try:
            schemas = data["components"]["schemas"]
        except KeyError:
            pass
        else:
            to_correct: list[str] = [
                key for key in schemas.keys() if not re.match("^[a-zA-Z0-9-_.]+$", key)
            ]
            for key in to_correct:
                schemas[self.sanitize_name(key)] = schemas[key]
                del schemas[key]

    def sanitize_refs(self, data):
        for key, value in data.items():
            if isinstance(value, dict):
                self.sanitize_refs(value)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, dict):
                        self.sanitize_refs(item)
            elif isinstance(key, str) and key == "$ref":
                assert isinstance(value, str)
                to_replace = None
                if not re.match("^[a-zA-Z0-9-_.]+$", value):
                    to_replace = self.sanitize_name(value)
                if to_replace:
                    data["$ref"] = to_replace

    def get_type_name_for_generic(self, name: str) -> str:
        """
        This method returns a type name for a generic type.
        """
        if self._use_programming_names:
            return self._get_programming_name(name)
        return self._get_descriptive_name(name)

    def _get_programming_name(self, name: str) -> str:
        """Programming-style names closer to actual type annotations"""
        # Replace invalid characters with underscores, but keep structure
        sanitized = (
            name.replace("[", "_")
            .replace("]", "")
            .replace(", ", "_")
            .replace(",", "_")
            .replace(" | ", "_Or_")
        )

        # Remove any remaining invalid characters
        sanitized = re.sub(r"[^a-zA-Z0-9_]", "_", sanitized)

        # Ensure it starts with a letter or underscore
        if sanitized and sanitized[0].isdigit():
            sanitized = f"T_{sanitized}"

        return sanitized

    def _get_descriptive_name(self, name: str) -> str:
        # Note: by default returns a string respectful of this requirement:
        # $ref values must be RFC3986-compliant percent-encoded URIs
        # Therefore, a generic that would be expressed in Python: Example[Foo, Bar]
        # and C# or TypeScript Example<Foo, Bar>
        # Becomes here represented as: ExampleOfFooAndBar
        if "[" not in name and "|" not in name:
            return name
        name = name.replace("[", "Of").replace("]", "")
        return re.sub(r"\s?\|\s?", "Or", re.sub(r",\s?", "And", name))


class APIDocsHandler(Generic[OpenAPIRootType], ABC):
    """
    Provides methods to handle the documentation for an API.
    """

    def __init__(
        self,
        *,
        ui_path: str = "/docs",
        json_spec_path: str = "openapi.json",
        yaml_spec_path: str = "openapi.yaml",
        preferred_format: Format = Format.JSON,
        anonymous_access: bool = True,
        serializer: Serializer | None = None,
        spec_file: str | None = None,
    ) -> None:
        self._handlers_docs: dict[Any, EndpointDocs] = {}
        self._controllers_docs: dict[Any, ControllerDocs] = {}
        self.use_docstrings: bool = True
        self.include: Callable[[str, Route], bool] | None = None
        self.json_spec_path = json_spec_path
        self.yaml_spec_path = yaml_spec_path
        self._json_docs: bytes = b""
        self._yaml_docs: bytes = b""
        self.preferred_format = preferred_format
        self.anonymous_access = anonymous_access
        self.ui_providers: list[UIProvider] = [SwaggerUIProvider(ui_path)]
        self._types_schemas = {}
        self.events = OpenAPIEvents(self)
        self.handle_optional_response_with_404 = True
        self._serializer = serializer
        self._spec_file = spec_file or os.environ.get("APP_SPEC_FILE")

    def __call__(
        self,
        doc: EndpointDocs | None = None,
        *,
        summary: str | None = None,
        description: str | None = None,
        tags: list[str] | None = None,
        parameters: Mapping[str, ParameterInfo] | None = None,
        request_body: RequestBodyInfo | None = None,
        responses: dict[ResponseStatusType, str | ResponseInfo] | None = None,
        ignored: bool | None = None,
        deprecated: bool | None = None,
        on_created: Callable[[Any, Any], None] | None = None,
        security: list[SecurityInfo] | None = None,
    ) -> Any:
        def decorator(fn):
            if doc:
                self._handlers_docs[fn] = doc
                return fn

            self._handlers_docs[fn] = EndpointDocs(
                summary=summary,
                description=description,
                tags=tags,
                request_body=request_body,
                responses=responses,
                parameters=parameters,
                ignored=ignored,
                deprecated=deprecated,
                on_created=on_created,
                security=security,
            )
            return fn

        return decorator

    def register(self, schema) -> Any:
        """
        Registers a schema for a class. When the documentation handler needs
        to obtain a schema for the decorated type, it uses the explicity schema rather
        than an auto-generated schema.
        """

        def class_decorator(cls):
            self.set_type_schema(cls, schema)
            return cls

        return class_decorator

    def set_type_schema(self, object_type, schema) -> None:
        """
        Sets a schema to be used for a class. When the documentation handler needs
        to obtain a schema for the decorated type, it uses the explicity schema rather
        than an auto-generated schema.
        """
        if isinstance(schema, dict):
            self._types_schemas[object_type] = DirectSchema(schema)
        else:
            self._types_schemas[object_type] = schema

    def get_controller_docs(self, obj: Any) -> ControllerDocs | None:
        return self._controllers_docs.get(obj)

    def get_controller_docs_or_set(self, obj: Any) -> ControllerDocs:
        if obj in self._controllers_docs:
            return self._controllers_docs[obj]
        docs = ControllerDocs()
        self._controllers_docs[obj] = docs
        return docs

    def get_handler_docs(self, obj: Any) -> EndpointDocs | None:
        return self._handlers_docs.get(obj)

    def get_handler_docs_or_set(self, obj: Any) -> EndpointDocs:
        if obj in self._handlers_docs:
            return self._handlers_docs[obj]
        docs = EndpointDocs()
        self._handlers_docs[obj] = docs
        return docs

    def get_summary(self, handler: Any) -> str | None:
        docs = self.get_handler_docs(handler)
        return docs.summary if docs else None

    def get_description(self, handler: Any) -> str | None:
        docs = self.get_handler_docs(handler)
        return docs.description if docs else None

    def ignore(self, value: bool = True):
        """Excludes a request handler from API documentation."""

        def decorator(fn):
            self.get_handler_docs_or_set(fn).ignored = value
            return fn

        return decorator

    def deprecated(self):
        def decorator(fn):
            self.get_handler_docs_or_set(fn).deprecated = True
            return fn

        return decorator

    def summary(self, text: str):
        """Assigns a summary to a request handler."""

        def decorator(fn):
            self.get_handler_docs_or_set(fn).summary = text
            return fn

        return decorator

    def tags(self, *tags: str):
        """Assigns tags to a controller or a request handler."""

        def decorator(obj):
            if inspect.isclass(obj) and issubclass(obj, Controller):
                self.get_controller_docs_or_set(obj).tags = list(tags)
            else:
                self.get_handler_docs_or_set(obj).tags = list(tags)
            return obj

        return decorator

    def _get_request_handler(self, route: Route) -> Any:
        if hasattr(route.handler, "root_fn"):
            return route.handler.root_fn
        # this happens rarely, when an app doesn't apply any middleware and
        # any normalization
        return route.handler  # pragma: no cover

    def get_handler_tags(self, handler: Any) -> list[str] | None:
        docs = self.get_handler_docs(handler)
        if docs and docs.tags:
            return docs.tags

        if hasattr(handler, "controller_type"):
            # support specific tags
            controller_docs = self.get_controller_docs(handler.controller_type)
            if controller_docs and controller_docs.tags:
                return controller_docs.tags
            # default to controller's class name for the tags
            return [handler.controller_type.class_name().title()]

        return None

    def is_deprecated(self, handler: Any) -> bool | None:
        docs = self.get_handler_docs(handler)
        return docs.deprecated if docs else None

    def router_to_paths_dict(
        self, router: Router, mapper: Callable[[Route], T]
    ) -> dict[str, dict[str, T]]:
        routes_dictionary: dict[str, dict[str, T]] = {}

        for method, routes in router.routes.items():
            if b"_" in method:
                # Non standard method, used internally to support more scenarios.
                # This is used for WebSocket.
                continue

            for route in routes:
                key = route.mustache_pattern

                if self.include and not self.include(key, route):
                    continue

                handler = self._get_request_handler(route)
                docs = self.get_handler_docs(handler)

                if docs and docs.ignored:
                    continue

                if key not in routes_dictionary:
                    if "*" in key:
                        # ignore catch-all routes from api docs
                        continue
                    routes_dictionary[key] = {}
                routes_dictionary[key][method.decode("utf8").lower()] = mapper(route)

        return routes_dictionary

    def get_spec_path(self) -> str:
        if self.preferred_format == Format.JSON:
            return self.json_spec_path

        if self.preferred_format == Format.YAML:
            return self.yaml_spec_path

        raise OpenAPIEndpointException(
            f"Unhandled preferred format {self.preferred_format}"
        )

    def register_docs_handler(self, app: Application) -> None:
        current_time = utcnow().timestamp()

        # Note: the first routes below are added for backward compatibility.
        # The ui providers routes are to support relative paths in the UI.
        @self.ignore()
        @allow_anonymous(self.anonymous_access)
        @app.router.route(self.json_spec_path, methods=["GET", "HEAD"])
        def get_open_api_json(request: Request):
            return get_response_for_static_content(
                request,
                b"application/json",
                self._json_docs,
                current_time,
                cache_time=1,
            )

        @self.ignore()
        @allow_anonymous(self.anonymous_access)
        @app.router.route(self.yaml_spec_path, methods=["GET", "HEAD"])
        def get_open_api_yaml(request: Request):
            return get_response_for_static_content(
                request, b"text/yaml", self._yaml_docs, current_time, cache_time=1
            )

        for ui_provider in self.ui_providers:
            app.router.add_get(
                join_prefix(ui_provider.ui_path, self.json_spec_path), get_open_api_json
            )
            app.router.add_get(
                join_prefix(ui_provider.ui_path, self.yaml_spec_path), get_open_api_yaml
            )

    def normalize_example(self, value: Any) -> Any:
        """
        This method is used to ensure that YAML representations of objects look
        exactly the same as JSON representations.
        """
        return json.loads(dumps(value))

    @abstractmethod
    def generate_documentation(self, app: Application) -> OpenAPIRootType:
        """Produces the object that describes the API."""

    def on_docs_generated(self, docs: OpenAPIRootType) -> None:
        """
        Extensibility point. Override this method to modify an OpenAPI object
        before it is serialized to JSON and YAML format.
        """

    def get_ui_page_title(self) -> str:
        return "API Docs"  # pragma: no cover

    def _get_spec_file_paths(self, spec_file: str) -> tuple[str, str]:
        """
        Returns (json_path, yaml_path) derived from a given spec file path.
        If the extension is .yaml or .yml, the JSON companion uses the same base
        with .json. Otherwise the YAML companion uses the same base with .yaml.
        """
        base, ext = os.path.splitext(spec_file)
        if ext.lower() in (".yaml", ".yml"):
            return base + ".json", spec_file
        json_path = spec_file if ext == ".json" else spec_file + ".json"
        return json_path, base + ".yaml"

    def _load_spec_from_file(self, spec_file: str) -> bool:
        """
        Loads pre-baked OpenAPI specification bytes from disk.
        Reads both the JSON and YAML variants. Returns True if both files are
        found and loaded, False if either is missing (falling back to generation).
        """
        json_path, yaml_path = self._get_spec_file_paths(spec_file)
        if not os.path.isfile(json_path) or not os.path.isfile(yaml_path):
            return False
        with open(json_path, "rb") as fp:
            self._json_docs = fp.read()
        with open(yaml_path, "rb") as fp:
            self._yaml_docs = fp.read()
        return True

    def save_spec(self, destination: str) -> None:
        """
        Saves the current in-memory OpenAPI specification to disk.
        Both JSON and YAML variants are always written, regardless of the
        extension given in *destination*.

        This is meant to be used to "bake" the spec at build/CI time (without
        ``PYTHONOPTIMIZE=2``) so that it can be loaded at runtime when docstrings
        are stripped.

        **Typical workflow**

        1. Bake the spec once (e.g. in a CI step, without ``-OO``)::

            # bake_spec.py
            import asyncio
            from myapp import app, docs

            asyncio.run(app.start())
            docs.save_spec("./openapi.json")
            # also writes ./openapi.yaml

        2. Ship the baked files alongside the application.

        3. At runtime (TEST / PROD) set the environment variable so that
           BlackSheep loads the baked spec instead of regenerating it::

            APP_SPEC_FILE=openapi.json

           No code change is needed between environments.  Alternatively,
           pass the path explicitly::

            docs = OpenAPIHandler(
                info=Info("My API", "1.0"),
                spec_file="openapi.json",
            )

           If the files do not exist yet when the application starts, they are
           generated and saved automatically on the first startup, then loaded
           from disk on every subsequent startup.

        Args:
            destination: file path with a ``.json`` or ``.yaml``/``.yml``
                extension.  The companion format is written next to it
                automatically.
        """
        if not self._json_docs and not self._yaml_docs:
            raise RuntimeError(
                "The specification has not been built yet. "
                "Call save_spec() only after the application has started "
                "(e.g. after asyncio.run(app.start()))."
            )
        json_path, yaml_path = self._get_spec_file_paths(destination)
        with open(json_path, "wb") as fp:
            fp.write(self._json_docs)
        with open(yaml_path, "wb") as fp:
            fp.write(self._yaml_docs)

    async def build_docs(self, app: Application) -> None:
        spec_file = self._spec_file
        if spec_file and self._load_spec_from_file(spec_file):
            # Files are read from file system
            ...
        else:
            docs = self.generate_documentation(app)
            self.on_docs_generated(docs)
            serializer = self._serializer or DefaultSerializer()
            self._json_docs = serializer.to_json(docs).encode("utf8")
            self._yaml_docs = serializer.to_yaml(docs).encode("utf8")
            if spec_file:
                self.save_spec(spec_file)

        ui_options = UIOptions(
            spec_url=self.get_spec_path(), page_title=self.get_ui_page_title()
        )

        for ui_provider in self.ui_providers:
            ui_provider.build_ui(ui_options)

    def bind_app(self, app: Application) -> None:
        if app.started:
            raise TypeError(
                "The application is already started. "
                "Use this method before starting the application."
            )

        for ui_provider in self.ui_providers:
            ui_handler = ui_provider.get_ui_handler()
            ui_handler = self.ignore()(ui_handler)
            ui_handler = allow_anonymous(self.anonymous_access)(ui_handler)
            app.router.add_get(ui_provider.ui_path, ui_handler)

        self.register_docs_handler(app)

        app.after_start += self.build_docs
