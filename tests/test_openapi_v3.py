import json
import sys
from collections.abc import AsyncGenerator, AsyncIterable, AsyncIterator
from dataclasses import dataclass
from datetime import date, datetime
from enum import IntEnum
from typing import Generic, Literal, Mapping, Sequence, TypeVar, Union
from uuid import UUID

if sys.version_info >= (3, 9):
    from typing import Annotated

import pytest
from openapidocs.common import Format, Serializer
from openapidocs.v3 import (
    APIKeySecurity,
    HTTPSecurity,
    Info,
    MediaType,
    OAuth2Security,
    OAuthFlow,
    OAuthFlows,
    OpenIdConnectSecurity,
    ParameterLocation,
    Reference,
    Schema,
    ValueFormat,
    ValueType,
)
from pydantic import VERSION as PYDANTIC_LIB_VERSION
from pydantic import BaseModel, Field, HttpUrl
from pydantic.types import (
    UUID4,
    NegativeFloat,
    PositiveInt,
    condecimal,
    confloat,
    conint,
)

from blacksheep.contents import FileBuffer
from blacksheep.messages import Response
from blacksheep.server.application import Application
from blacksheep.server.bindings import FromFile, FromFiles, FromForm, FromText
from blacksheep.server.controllers import APIController
from blacksheep.server.openapi.common import (
    ContentInfo,
    DefaultSerializer,
    EndpointDocs,
    OpenAPIEndpointException,
    ResponseInfo,
    SecurityInfo,
)
from blacksheep.server.openapi.exceptions import DuplicatedContentTypeDocsException
from blacksheep.server.openapi.v3 import (
    DataClassTypeHandler,
    OpenAPIHandler,
    PydanticModelTypeHandler,
    Tag,
    check_union,
)
from blacksheep.server.routing import RoutesRegistry

GenericModel = BaseModel

PYDANTIC_VERSION = 2

if int(PYDANTIC_LIB_VERSION[0]) < 2:
    from pydantic.generics import GenericModel

    PYDANTIC_VERSION = 1

try:
    from pydantic import field_validator
except ImportError:
    # Pydantic v1
    from pydantic import validator as field_validator


T = TypeVar("T")
U = TypeVar("U")


@dataclass
class DateTest:
    one: date
    two: datetime


class PydExampleWithSpecificTypes(BaseModel):
    url: HttpUrl


class PydCat(BaseModel):
    id: int
    name: str
    childs: list[UUID4]


class PydPaginatedSetOfCat(BaseModel):
    items: list[PydCat]
    total: int


class PydTypeWithChildModels(BaseModel):
    child: PydPaginatedSetOfCat
    friend: PydExampleWithSpecificTypes


class PlainClass:
    id: int
    name: str


@dataclass
class Cat:
    id: int
    name: str


@dataclass
class CreateCatInput:
    name: str


@dataclass
class CatOwner:
    id: int
    first_name: str
    last_name: str


@dataclass
class CatDetails(Cat):
    owner: CatOwner
    friends: list[int]


@dataclass
class CreateCatImages:
    images: list[str]


@dataclass
class Combo(Generic[T, U]):
    item_one: T
    item_two: U


@dataclass
class PaginatedSet(Generic[T]):
    items: list[T]
    total: int


@dataclass
class Validated(Generic[T]):
    data: T
    error: str


@dataclass
class SubValidated(Generic[T]):
    sub: Validated[T]


class FooLevel(IntEnum):
    BASIC = 1
    MEDIUM = 2
    SUPER = 3


@dataclass
class Foo:
    a: str
    b: bool
    level: FooLevel | None = None


@dataclass
class CreateFooInput:
    a: str
    b: bool
    level: FooLevel | None = None


@dataclass
class Ufo:
    b: bool
    c: str


@dataclass
class ForwardRefExample:
    value: "PaginatedSet[Cat]"


@dataclass
class GenericWithForwardRefExample(Generic[T]):
    ufo: "Ufo"
    value: "PaginatedSet[T]"


class Error(BaseModel):
    code: int
    message: str


class DataModel(BaseModel):
    numbers: list[int]
    people: list[str]


class PydResponse(GenericModel, Generic[T]):
    data: T | None
    error: Error | None

    @field_validator("error")
    def check_consistency(cls, v, values):
        if v is not None and values["data"] is not None:
            raise ValueError("must not provide both data and error")
        if v is None and values.get("data") is None:
            raise ValueError("must provide data or error")
        return v


class PydConstrained(BaseModel):
    a: PositiveInt
    b: NegativeFloat
    big_int: conint(gt=1000, lt=1024)

    big_float: confloat(gt=1000.0, lt=1024.0)
    unit_interval: confloat(ge=0, le=1)

    decimal_positive: condecimal(gt=0)
    decimal_negative: condecimal(lt=0)


def get_app() -> Application:
    app = Application()
    app.controllers_router = RoutesRegistry()
    return app


def get_cats_api() -> Application:
    app = get_app()
    get = app.router.get
    post = app.router.post
    delete = app.router.delete

    @get("/api/cats")
    def get_cats() -> PaginatedSet[Cat]: ...

    @get("/api/cats/{cat_id}")
    def get_cat_details(cat_id: int) -> CatDetails: ...

    @post("/api/cats")
    def create_cat(input: CreateCatInput) -> Cat: ...

    @delete("/api/cats/{cat_id}")
    def delete_cat(cat_id: int) -> None: ...

    @post("/api/cats/{cat_id}/images")
    def upload_images(cat_id: int, images: FromForm[CreateCatImages]) -> None: ...

    return app


def get_cats_annotated_api() -> Application:
    app = get_app()
    get = app.router.get
    post = app.router.post
    delete = app.router.delete

    @get("/api/cats")
    def get_cats_annotated() -> Annotated[Response, PaginatedSet[Cat]]: ...

    @get("/api/cats_2")
    def get_cats_annotated_2() -> Annotated[Response, PaginatedSet[Cat], list[Cat]]: ...

    @get("/api/cats_3")
    def get_cats_annotated_3() -> (
        Annotated[Response, PaginatedSet[Cat] | list[Cat]]
    ): ...

    @get("/api/cats/{cat_id}")
    def get_cat_details_annotated(cat_id: int) -> Annotated[Response, CatDetails]: ...

    @post("/api/cats")
    def create_cat_annotated(input: CreateCatInput) -> Annotated[Response, Cat]: ...

    @delete("/api/cats/{cat_id}")
    def delete_cat_annotated(cat_id: int) -> Annotated[Response, None]: ...

    return app


@pytest.fixture(scope="function")
def docs() -> OpenAPIHandler:
    # example documentation
    return OpenAPIHandler(info=Info("Example", "0.0.1"))


class CapitalizeOperationDocs(OpenAPIHandler):
    def get_operation_id(self, docs: EndpointDocs | None, handler) -> str:
        return handler.__name__.capitalize().replace("_", " ")


@pytest.fixture
def capitalize_operation_id_docs() -> CapitalizeOperationDocs:
    return CapitalizeOperationDocs(info=Info("Example", "0.0.1"))


@pytest.fixture
def serializer() -> Serializer:
    return Serializer()


async def test_raises_for_started_app(docs):
    app = get_app()

    await app.start()

    with pytest.raises(TypeError):
        docs.bind_app(app)


async def test_raises_for_duplicated_content_example(docs):
    app = get_app()

    @app.router.get("/")
    @docs(
        responses={
            200: ResponseInfo("Example", content=[ContentInfo(Foo), ContentInfo(Foo)])
        }
    )
    async def example(): ...

    with pytest.raises(DuplicatedContentTypeDocsException):
        docs.bind_app(app)
        await app.start()


@pytest.mark.parametrize(
    "annotation,expected_result",
    [
        (Foo, [False, Foo]),
        (Foo | None, [True, Foo]),
        (Foo | None, [True, Foo]),
        (None | Foo, [True, Foo]),
    ],
)
def test_check_union(annotation, expected_result):
    assert check_union(annotation) == tuple(expected_result)


def test_register_schema_can_handle_classes_with_same_name(docs):
    @dataclass
    class FooX:
        x: str

    FooX.__name__ = "Foo"

    docs.register_schema_for_type(Foo)
    docs.register_schema_for_type(FooX)

    foo_schema = docs.components.schemas["Foo"]
    foox_schema = docs.components.schemas["Foo1"]

    assert foo_schema is not None
    assert foox_schema is not None

    assert isinstance(foo_schema, Schema)
    assert isinstance(foox_schema, Schema)

    assert "x" in foox_schema.properties
    assert "a" in foo_schema.properties


def test_register_schema_handles_repeated_calls(docs):
    docs.register_schema_for_type(Foo)
    docs.register_schema_for_type(Foo)
    docs.register_schema_for_type(Foo)

    assert docs.components.schemas is not None
    assert len(docs.components.schemas) == 1
    foo_schema = docs.components.schemas["Foo"]
    assert "Foo1" not in docs.components.schemas

    assert foo_schema is not None
    assert isinstance(foo_schema, Schema)
    assert "a" in foo_schema.properties


def test_handles_forward_refs(docs):
    @dataclass
    class Friend:
        foo: "Foo"

    docs.register_schema_for_type(Foo)
    docs.register_schema_for_type(Friend)

    assert docs.components.schemas is not None
    assert len(docs.components.schemas) == 2
    friend_schema = docs.components.schemas["Friend"]

    assert friend_schema is not None
    assert isinstance(friend_schema, Schema)
    assert friend_schema.properties["foo"] == Reference(ref="#/components/schemas/Foo")


def test_register_schema_for_enum(docs):
    docs.register_schema_for_type(FooLevel)

    assert docs.components.schemas is not None
    assert len(docs.components.schemas) == 1
    schema = docs.components.schemas["FooLevel"]

    assert isinstance(schema, Schema)

    assert schema is not None
    assert schema.type == ValueType.INTEGER
    assert schema.enum == [x.value for x in FooLevel]


def test_try_get_schema_for_enum_returns_none_for_not_enum(docs):
    assert docs._try_get_schema_for_enum(Foo) is None


def test_get_parameters_returns_non_for_object_without_binders(docs):
    assert docs.get_parameters(Foo) is None
    assert docs.get_request_body(Foo) is None


def test_get_content_from_response_info_returns_none_for_missing_content(docs):
    assert docs._get_content_from_response_info(None) is None


def test_open_api_handler_object_handlers(docs: OpenAPIHandler):
    assert docs.object_types_handlers is not None
    assert isinstance(docs.object_types_handlers[0], DataClassTypeHandler)
    assert isinstance(docs.object_types_handlers[1], PydanticModelTypeHandler)


def test_open_api_handler_get_fields(docs: OpenAPIHandler):
    assert docs.get_fields(None) == []


@pytest.mark.parametrize(
    "json_path,yaml_path,preferred_format,expected_result",
    [
        ["foo.json", "foo.yaml", Format.YAML, "foo.yaml"],
        ["foo.json", "foo.yaml", Format.JSON, "foo.json"],
        ["/openapi.json", "/openapi.yaml", Format.YAML, "/openapi.yaml"],
    ],
)
def test_get_spec_path_preferred_format(
    json_path, yaml_path, preferred_format, expected_result
):
    docs = OpenAPIHandler(
        info=Info("Example", "0.0.1"),
        json_spec_path=json_path,
        yaml_spec_path=yaml_path,
        preferred_format=preferred_format,
    )

    assert docs.get_spec_path() == expected_result


def test_get_spec_path_raises_for_unsupported_preferred_format(docs):
    docs.preferred_format = "NOPE"  # type: ignore

    with pytest.raises(OpenAPIEndpointException):
        docs.get_spec_path()


def test_dates_handling(docs: OpenAPIHandler, serializer: Serializer):
    docs.register_schema_for_type(DateTest)

    assert docs.components.schemas is not None
    schema = docs.components.schemas["DateTest"]

    assert isinstance(schema, Schema)

    yaml = serializer.to_yaml(docs.generate_documentation(get_app()))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths: {}
components:
    schemas:
        DateTest:
            type: object
            required:
            - one
            - two
            properties:
                one:
                    type: string
                    format: date
                    nullable: false
                two:
                    type: string
                    format: date-time
                    nullable: false
tags: []
""".strip()


def test_register_schema_for_generic_with_list(
    docs: OpenAPIHandler, serializer: Serializer
):
    docs.register_schema_for_type(PaginatedSet[Foo])

    assert docs.components.schemas is not None
    schema = docs.components.schemas["PaginatedSetOfFoo"]

    assert isinstance(schema, Schema)

    yaml = serializer.to_yaml(docs.generate_documentation(get_app()))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths: {}
components:
    schemas:
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        PaginatedSetOfFoo:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Foo'
                total:
                    type: integer
                    format: int64
                    nullable: false
tags: []
""".strip()


def test_register_schema_for_multiple_generic_with_list(
    docs: OpenAPIHandler, serializer: Serializer
):
    docs.register_schema_for_type(PaginatedSet[Foo])
    docs.register_schema_for_type(PaginatedSet[Ufo])

    assert docs.components.schemas is not None
    schema = docs.components.schemas["PaginatedSetOfFoo"]
    assert isinstance(schema, Schema)

    schema = docs.components.schemas["PaginatedSetOfUfo"]
    assert isinstance(schema, Schema)

    yaml = serializer.to_yaml(docs.generate_documentation(get_app()))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths: {}
components:
    schemas:
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        PaginatedSetOfFoo:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Foo'
                total:
                    type: integer
                    format: int64
                    nullable: false
        Ufo:
            type: object
            required:
            - b
            - c
            properties:
                b:
                    type: boolean
                    nullable: false
                c:
                    type: string
                    nullable: false
        PaginatedSetOfUfo:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Ufo'
                total:
                    type: integer
                    format: int64
                    nullable: false
tags: []
""".strip()


def test_register_schema_for_generic_with_property(
    docs: OpenAPIHandler, serializer: Serializer
):
    docs.register_schema_for_type(Validated[Foo])

    assert docs.components.schemas is not None
    schema = docs.components.schemas["ValidatedOfFoo"]

    assert isinstance(schema, Schema)

    yaml = serializer.to_yaml(docs.generate_documentation(get_app()))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths: {}
components:
    schemas:
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        ValidatedOfFoo:
            type: object
            required:
            - data
            - error
            properties:
                data:
                    $ref: '#/components/schemas/Foo'
                error:
                    type: string
                    nullable: false
tags: []
""".strip()


def test_register_schema_for_generic_sub_property(
    docs: OpenAPIHandler, serializer: Serializer
):
    docs.register_schema_for_type(Validated[Foo])
    docs.register_schema_for_type(SubValidated[Foo])

    assert docs.components.schemas is not None
    schema = docs.components.schemas["SubValidatedOfFoo"]

    assert isinstance(schema, Schema)

    yaml = serializer.to_yaml(docs.generate_documentation(get_app()))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths: {}
components:
    schemas:
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        ValidatedOfFoo:
            type: object
            required:
            - data
            - error
            properties:
                data:
                    $ref: '#/components/schemas/Foo'
                error:
                    type: string
                    nullable: false
        SubValidatedOfFoo:
            type: object
            required:
            - sub
            properties:
                sub:
                    $ref: '#/components/schemas/ValidatedOfFoo'
tags: []
""".strip()


async def test_register_schema_for_multi_generic(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.route("/combo")
    def combo_example() -> Combo[Cat, Foo]: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /combo:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/ComboOfCatAndFoo'
            operationId: combo_example
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        ComboOfCatAndFoo:
            type: object
            required:
            - item_one
            - item_two
            properties:
                item_one:
                    $ref: '#/components/schemas/Cat'
                item_two:
                    $ref: '#/components/schemas/Foo'
tags: []
""".strip()


async def test_register_schema_for_generic_with_list_reusing_ref(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()
    docs.bind_app(app)

    @docs(tags=["B tag"])
    @app.router.route("/one")
    def one() -> PaginatedSet[Cat]: ...

    @docs(tags=["A tag"])
    @app.router.route("/two")
    def two() -> PaginatedSet[Cat]: ...

    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /one:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            tags:
            - B tag
            operationId: one
    /two:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            tags:
            - A tag
            operationId: two
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
tags:
-   name: A tag
-   name: B tag
""".strip()


def test_get_type_name_raises_for_invalid_object_type(docs: OpenAPIHandler):
    with pytest.raises(ValueError):
        docs.get_type_name(10)


async def test_handling_of_forward_references(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.route("/")
    def forward_ref_example() -> ForwardRefExample: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/ForwardRefExample'
            operationId: forward_ref_example
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
        ForwardRefExample:
            type: object
            required:
            - value
            properties:
                value:
                    $ref: '#/components/schemas/PaginatedSetOfCat'
tags: []
""".strip()


async def test_handling_of_normal_class(docs: OpenAPIHandler, serializer: Serializer):
    """
    Plain classes are simply ignored, since their handling would be ambiguous:
    should the library inspect type annotations, __dict__?
    (in fact, the built-in json module throws for them).
    """
    app = get_app()

    @app.router.route("/")
    def plain_class() -> PlainClass: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                nullable: false
            operationId: plain_class
components: {}
tags: []
""".strip()


async def test_handling_of_pydantic_class_with_generic(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.route("/")
    def home() -> PydPaginatedSetOfCat: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    if PYDANTIC_VERSION == 1:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydPaginatedSetOfCat'
            operationId: home
components:
    schemas:
        PydCat:
            title: PydCat
            type: object
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    title: Childs
                    type: array
                    items:
                        type: string
                        format: uuid4
            required:
            - id
            - name
            - childs
        PydPaginatedSetOfCat:
            title: PydPaginatedSetOfCat
            type: object
            properties:
                items:
                    title: Items
                    type: array
                    items:
                        $ref: '#/components/schemas/PydCat'
                total:
                    title: Total
                    type: integer
            required:
            - items
            - total
tags: []
""".strip()
    else:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydPaginatedSetOfCat'
            operationId: home
components:
    schemas:
        PydCat:
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    items:
                        format: uuid4
                        type: string
                    title: Childs
                    type: array
            required:
            - id
            - name
            - childs
            title: PydCat
            type: object
        PydPaginatedSetOfCat:
            properties:
                items:
                    items:
                        $ref: '#/components/schemas/PydCat'
                    title: Items
                    type: array
                total:
                    title: Total
                    type: integer
            required:
            - items
            - total
            title: PydPaginatedSetOfCat
            type: object
tags: []
""".strip()


async def test_handling_of_pydantic_class_with_child_models(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.route("/")
    def home() -> PydTypeWithChildModels: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    if PYDANTIC_VERSION == 1:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydTypeWithChildModels'
            operationId: home
components:
    schemas:
        PydCat:
            title: PydCat
            type: object
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    title: Childs
                    type: array
                    items:
                        type: string
                        format: uuid4
            required:
            - id
            - name
            - childs
        PydPaginatedSetOfCat:
            title: PydPaginatedSetOfCat
            type: object
            properties:
                items:
                    title: Items
                    type: array
                    items:
                        $ref: '#/components/schemas/PydCat'
                total:
                    title: Total
                    type: integer
            required:
            - items
            - total
        PydExampleWithSpecificTypes:
            title: PydExampleWithSpecificTypes
            type: object
            properties:
                url:
                    title: Url
                    minLength: 1
                    maxLength: 2083
                    format: uri
                    type: string
            required:
            - url
        PydTypeWithChildModels:
            title: PydTypeWithChildModels
            type: object
            properties:
                child:
                    $ref: '#/components/schemas/PydPaginatedSetOfCat'
                friend:
                    $ref: '#/components/schemas/PydExampleWithSpecificTypes'
            required:
            - child
            - friend
tags: []
    """.strip()
    else:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydTypeWithChildModels'
            operationId: home
components:
    schemas:
        PydCat:
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    items:
                        format: uuid4
                        type: string
                    title: Childs
                    type: array
            required:
            - id
            - name
            - childs
            title: PydCat
            type: object
        PydExampleWithSpecificTypes:
            properties:
                url:
                    format: uri
                    maxLength: 2083
                    minLength: 1
                    title: Url
                    type: string
            required:
            - url
            title: PydExampleWithSpecificTypes
            type: object
        PydPaginatedSetOfCat:
            properties:
                items:
                    items:
                        $ref: '#/components/schemas/PydCat'
                    title: Items
                    type: array
                total:
                    title: Total
                    type: integer
            required:
            - items
            - total
            title: PydPaginatedSetOfCat
            type: object
        PydTypeWithChildModels:
            properties:
                child:
                    $ref: '#/components/schemas/PydPaginatedSetOfCat'
                friend:
                    $ref: '#/components/schemas/PydExampleWithSpecificTypes'
            required:
            - child
            - friend
            title: PydTypeWithChildModels
            type: object
tags: []
    """.strip()


async def test_handling_of_pydantic_class_in_generic(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.route("/")
    def home() -> PaginatedSet[PydCat]: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    if PYDANTIC_VERSION == 1:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfPydCat'
            operationId: home
components:
    schemas:
        PydCat:
            title: PydCat
            type: object
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    title: Childs
                    type: array
                    items:
                        type: string
                        format: uuid4
            required:
            - id
            - name
            - childs
        PaginatedSetOfPydCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/PydCat'
                total:
                    type: integer
                    format: int64
                    nullable: false
tags: []
    """.strip()
    else:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfPydCat'
            operationId: home
components:
    schemas:
        PydCat:
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    items:
                        format: uuid4
                        type: string
                    title: Childs
                    type: array
            required:
            - id
            - name
            - childs
            title: PydCat
            type: object
        PaginatedSetOfPydCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/PydCat'
                total:
                    type: integer
                    format: int64
                    nullable: false
tags: []
""".strip()


async def test_handling_of_sequence(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()

    @app.router.route("/")
    def home() -> Sequence[Cat]: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                type: array
                                nullable: false
                                items:
                                    $ref: '#/components/schemas/Cat'
            operationId: home
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
tags: []
""".strip()


@pytest.mark.asyncio
async def test_handling_of_mapping(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()

    @app.router.route("/")
    def home() -> Mapping[str, Mapping[int, list[Cat]]]: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == r"""
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                type: object
                                additionalProperties:
                                    type: object
                                    additionalProperties:
                                        type: array
                                        nullable: false
                                        items:
                                            $ref: '#/components/schemas/Cat'
                                    nullable: false
                                nullable: false
            operationId: home
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
tags: []
""".strip()


def test_handling_of_generic_with_forward_references(docs: OpenAPIHandler):
    with pytest.warns(UserWarning):
        docs.register_schema_for_type(GenericWithForwardRefExample[Cat])


async def test_cats_api(docs: OpenAPIHandler, serializer: Serializer):
    app = get_cats_api()
    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /api/cats:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            operationId: get_cats
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
            operationId: create_cat
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateCatInput'
                required: true
    /api/cats/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/CatDetails'
            operationId: get_cat_details
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
        delete:
            responses:
                '204':
                    description: Success response
            operationId: delete_cat
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
    /api/cats/{cat_id}/images:
        post:
            responses:
                '204':
                    description: Success response
            operationId: upload_images
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
            requestBody:
                content:
                    multipart/form-data:
                        schema:
                            $ref: '#/components/schemas/CreateCatImages'
                    application/x-www-form-urlencoded:
                        schema:
                            $ref: '#/components/schemas/CreateCatImages'
                required: true
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
        CreateCatInput:
            type: object
            required:
            - name
            properties:
                name:
                    type: string
                    nullable: false
        CatOwner:
            type: object
            required:
            - id
            - first_name
            - last_name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                first_name:
                    type: string
                    nullable: false
                last_name:
                    type: string
                    nullable: false
        CatDetails:
            type: object
            required:
            - id
            - name
            - owner
            - friends
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
                owner:
                    $ref: '#/components/schemas/CatOwner'
                friends:
                    type: array
                    nullable: false
                    items:
                        type: integer
                        format: int64
                        nullable: false
        CreateCatImages:
            type: object
            required:
            - images
            properties:
                images:
                    type: array
                    nullable: false
                    items:
                        type: string
                        nullable: false
tags: []
""".strip()


async def test_cats_api_capital_operations_ids(
    capitalize_operation_id_docs: CapitalizeOperationDocs,
    serializer: Serializer,
):
    app = get_cats_api()
    docs = capitalize_operation_id_docs

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /api/cats:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            operationId: Get cats
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
            operationId: Create cat
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateCatInput'
                required: true
    /api/cats/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/CatDetails'
            operationId: Get cat details
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
        delete:
            responses:
                '204':
                    description: Success response
            operationId: Delete cat
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
    /api/cats/{cat_id}/images:
        post:
            responses:
                '204':
                    description: Success response
            operationId: Upload images
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
            requestBody:
                content:
                    multipart/form-data:
                        schema:
                            $ref: '#/components/schemas/CreateCatImages'
                    application/x-www-form-urlencoded:
                        schema:
                            $ref: '#/components/schemas/CreateCatImages'
                required: true
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
        CreateCatInput:
            type: object
            required:
            - name
            properties:
                name:
                    type: string
                    nullable: false
        CatOwner:
            type: object
            required:
            - id
            - first_name
            - last_name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                first_name:
                    type: string
                    nullable: false
                last_name:
                    type: string
                    nullable: false
        CatDetails:
            type: object
            required:
            - id
            - name
            - owner
            - friends
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
                owner:
                    $ref: '#/components/schemas/CatOwner'
                friends:
                    type: array
                    nullable: false
                    items:
                        type: integer
                        format: int64
                        nullable: false
        CreateCatImages:
            type: object
            required:
            - images
            properties:
                images:
                    type: array
                    nullable: false
                    items:
                        type: string
                        nullable: false
tags: []
""".strip()


async def test_cats_annotated_api(docs: OpenAPIHandler, serializer: Serializer):
    app = get_cats_annotated_api()
    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /api/cats:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            operationId: get_cats_annotated
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
            operationId: create_cat_annotated
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateCatInput'
                required: true
    /api/cats_2:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/ResponseOfPaginatedSetOfCatAndListOfCat'
            operationId: get_cats_annotated_2
    /api/cats_3:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/UnionOfPaginatedSetOfCatAndListOfCat'
            operationId: get_cats_annotated_3
    /api/cats/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/CatDetails'
            operationId: get_cat_details_annotated
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
        delete:
            responses:
                '204':
                    description: Success response
            operationId: delete_cat_annotated
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
        CreateCatInput:
            type: object
            required:
            - name
            properties:
                name:
                    type: string
                    nullable: false
        ResponseOfPaginatedSetOfCatAndListOfCat:
            type: object
            anyOf:
            -   $ref: '#/components/schemas/PaginatedSetOfCat'
            -   type: array
                nullable: false
                items:
                    $ref: '#/components/schemas/Cat'
        UnionOfPaginatedSetOfCatAndListOfCat:
            type: object
            anyOf:
            -   $ref: '#/components/schemas/PaginatedSetOfCat'
            -   type: array
                nullable: false
                items:
                    $ref: '#/components/schemas/Cat'
        CatOwner:
            type: object
            required:
            - id
            - first_name
            - last_name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                first_name:
                    type: string
                    nullable: false
                last_name:
                    type: string
                    nullable: false
        CatDetails:
            type: object
            required:
            - id
            - name
            - owner
            - friends
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
                owner:
                    $ref: '#/components/schemas/CatOwner'
                friends:
                    type: array
                    nullable: false
                    items:
                        type: integer
                        format: int64
                        nullable: false
tags: []
""".strip()


async def test_cats_annotated_api_capital_operations_ids(
    capitalize_operation_id_docs: CapitalizeOperationDocs,
    serializer: Serializer,
):
    app = get_cats_annotated_api()
    docs = capitalize_operation_id_docs

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /api/cats:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            operationId: Get cats annotated
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
            operationId: Create cat annotated
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateCatInput'
                required: true
    /api/cats_2:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/ResponseOfPaginatedSetOfCatAndListOfCat'
            operationId: Get cats annotated 2
    /api/cats_3:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/UnionOfPaginatedSetOfCatAndListOfCat'
            operationId: Get cats annotated 3
    /api/cats/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/CatDetails'
            operationId: Get cat details annotated
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
        delete:
            responses:
                '204':
                    description: Success response
            operationId: Delete cat annotated
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
        CreateCatInput:
            type: object
            required:
            - name
            properties:
                name:
                    type: string
                    nullable: false
        ResponseOfPaginatedSetOfCatAndListOfCat:
            type: object
            anyOf:
            -   $ref: '#/components/schemas/PaginatedSetOfCat'
            -   type: array
                nullable: false
                items:
                    $ref: '#/components/schemas/Cat'
        UnionOfPaginatedSetOfCatAndListOfCat:
            type: object
            anyOf:
            -   $ref: '#/components/schemas/PaginatedSetOfCat'
            -   type: array
                nullable: false
                items:
                    $ref: '#/components/schemas/Cat'
        CatOwner:
            type: object
            required:
            - id
            - first_name
            - last_name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                first_name:
                    type: string
                    nullable: false
                last_name:
                    type: string
                    nullable: false
        CatDetails:
            type: object
            required:
            - id
            - name
            - owner
            - friends
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
                owner:
                    $ref: '#/components/schemas/CatOwner'
                friends:
                    type: array
                    nullable: false
                    items:
                        type: integer
                        format: int64
                        nullable: false
tags: []
""".strip()


async def test_handling_of_pydantic_types(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()

    @app.router.route("/")
    def home() -> PydExampleWithSpecificTypes: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    if PYDANTIC_VERSION == 1:
        assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydExampleWithSpecificTypes'
            operationId: home
components:
    schemas:
        PydExampleWithSpecificTypes:
            title: PydExampleWithSpecificTypes
            type: object
            properties:
                url:
                    title: Url
                    minLength: 1
                    maxLength: 2083
                    format: uri
                    type: string
            required:
            - url
tags: []
""".strip()
        return

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydExampleWithSpecificTypes'
            operationId: home
components:
    schemas:
        PydExampleWithSpecificTypes:
            properties:
                url:
                    format: uri
                    maxLength: 2083
                    minLength: 1
                    title: Url
                    type: string
            required:
            - url
            title: PydExampleWithSpecificTypes
            type: object
tags: []
""".strip()


async def test_pydantic_generic(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()

    @app.router.route("/")
    def home() -> PydResponse[PydCat]: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    if PYDANTIC_VERSION == 1:
        expected_result = """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydResponse[PydCat]'
            operationId: home
components:
    schemas:
        PydCat:
            title: PydCat
            type: object
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    title: Childs
                    type: array
                    items:
                        type: string
                        format: uuid4
            required:
            - id
            - name
            - childs
        Error:
            title: Error
            type: object
            properties:
                code:
                    title: Code
                    type: integer
                message:
                    title: Message
                    type: string
            required:
            - code
            - message
        PydResponse[PydCat]:
            title: PydResponse[PydCat]
            type: object
            properties:
                data:
                    $ref: '#/components/schemas/PydCat'
                error:
                    $ref: '#/components/schemas/Error'
tags: []
""".strip()
    elif PYDANTIC_VERSION == 2:
        expected_result = """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydResponse[PydCat]'
            operationId: home
components:
    schemas:
        Error:
            properties:
                code:
                    title: Code
                    type: integer
                message:
                    title: Message
                    type: string
            required:
            - code
            - message
            title: Error
            type: object
        PydCat:
            properties:
                id:
                    title: Id
                    type: integer
                name:
                    title: Name
                    type: string
                childs:
                    items:
                        format: uuid4
                        type: string
                    title: Childs
                    type: array
            required:
            - id
            - name
            - childs
            title: PydCat
            type: object
        PydResponse[PydCat]:
            properties:
                data:
                    anyOf:
                    -   $ref: '#/components/schemas/PydCat'
                    -   type: 'null'
                error:
                    anyOf:
                    -   $ref: '#/components/schemas/Error'
                    -   type: 'null'
            required:
            - data
            - error
            title: PydResponse[PydCat]
            type: object
tags: []
""".strip()
    else:
        raise RuntimeError("Missing expected_result")
    assert yaml.strip() == expected_result


async def test_pydantic_constrained_types(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()

    @app.router.route("/")
    def home() -> PydConstrained: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))
    expected_result: str

    if PYDANTIC_VERSION == 1:
        expected_result = """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydConstrained'
            operationId: home
components:
    schemas:
        PydConstrained:
            title: PydConstrained
            type: object
            properties:
                a:
                    title: A
                    exclusiveMinimum: 0
                    type: integer
                b:
                    title: B
                    exclusiveMaximum: 0
                    type: number
                big_int:
                    title: Big Int
                    exclusiveMinimum: 1000
                    exclusiveMaximum: 1024
                    type: integer
                big_float:
                    title: Big Float
                    exclusiveMinimum: 1000.0
                    exclusiveMaximum: 1024.0
                    type: number
                unit_interval:
                    title: Unit Interval
                    minimum: 0
                    maximum: 1
                    type: number
                decimal_positive:
                    title: Decimal Positive
                    exclusiveMinimum: 0
                    type: number
                decimal_negative:
                    title: Decimal Negative
                    exclusiveMaximum: 0
                    type: number
            required:
            - a
            - b
            - big_int
            - big_float
            - unit_interval
            - decimal_positive
            - decimal_negative
tags: []
""".strip()
    elif PYDANTIC_VERSION == 2:
        expected_result = r"""
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PydConstrained'
            operationId: home
components:
    schemas:
        PydConstrained:
            properties:
                a:
                    exclusiveMinimum: 0
                    title: A
                    type: integer
                b:
                    exclusiveMaximum: 0
                    title: B
                    type: number
                big_int:
                    exclusiveMaximum: 1024
                    exclusiveMinimum: 1000
                    title: Big Int
                    type: integer
                big_float:
                    exclusiveMaximum: 1024.0
                    exclusiveMinimum: 1000.0
                    title: Big Float
                    type: number
                unit_interval:
                    maximum: 1
                    minimum: 0
                    title: Unit Interval
                    type: number
                decimal_positive:
                    anyOf:
                    -   exclusiveMinimum: 0.0
                        type: number
                    -   pattern: ^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$
                        type: string
                    title: Decimal Positive
                decimal_negative:
                    anyOf:
                    -   exclusiveMaximum: 0.0
                        type: number
                    -   pattern: ^(?!^[-+.]*$)[+-]?0*\d*\.?\d*$
                        type: string
                    title: Decimal Negative
            required:
            - a
            - b
            - big_int
            - big_float
            - unit_interval
            - decimal_positive
            - decimal_negative
            title: PydConstrained
            type: object
tags: []
    """.strip()
    assert yaml.strip() == expected_result


@pytest.mark.skipif(PYDANTIC_VERSION < 2, reason="Requires Pydantic v2")
def test_pydantic_discriminator_mapping_uses_components_schemas(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    Pydantic emits JSON Schema pointers (#/$defs/Name) for discriminated unions.
    Those pointers appear both as `$ref` objects and as plain strings in
    `discriminator.mapping`. All of them must be rewritten to
    #/components/schemas/Name in the OpenAPI document.
    """
    app = get_app()

    class A(BaseModel):
        type: Literal["a"] = "a"
        x: int

    class B(BaseModel):
        type: Literal["b"] = "b"
        y: str

    class Root(BaseModel):
        details: Union[A, B] = Field(discriminator="type")

    docs.register_schema_for_type(Root)
    spec = serializer.to_obj(docs.generate_documentation(app))

    schemas = spec["components"]["schemas"]
    assert "A" in schemas
    assert "B" in schemas

    details = schemas["Root"]["properties"]["details"]
    assert details["oneOf"] == [
        {"$ref": "#/components/schemas/A"},
        {"$ref": "#/components/schemas/B"},
    ]
    assert details["discriminator"] == {
        "propertyName": "type",
        "mapping": {
            "a": "#/components/schemas/A",
            "b": "#/components/schemas/B",
        },
    }
    assert "#/$defs/" not in json.dumps(spec)


@pytest.mark.skipif(PYDANTIC_VERSION < 2, reason="Requires Pydantic v2")
def test_pydantic_dataclass_discriminator_mapping_uses_components_schemas(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    Same as above, for Pydantic dataclasses, which are handled by
    PydanticDataClassTypeHandler through TypeAdapter.
    """
    from pydantic.dataclasses import dataclass as pydantic_dataclass

    app = get_app()

    @pydantic_dataclass
    class DCA:
        type: Literal["a"] = "a"

    @pydantic_dataclass
    class DCB:
        type: Literal["b"] = "b"

    @pydantic_dataclass
    class DCRoot:
        details: Union[DCA, DCB] = Field(discriminator="type")

    docs.register_schema_for_type(DCRoot)
    spec = serializer.to_obj(docs.generate_documentation(app))

    schemas = spec["components"]["schemas"]
    assert "DCA" in schemas
    assert "DCB" in schemas

    details = schemas["DCRoot"]["properties"]["details"]
    assert details["discriminator"]["mapping"] == {
        "a": "#/components/schemas/DCA",
        "b": "#/components/schemas/DCB",
    }
    assert "#/$defs/" not in json.dumps(spec)


@pytest.mark.skipif(PYDANTIC_VERSION < 2, reason="Requires Pydantic v2")
def test_pydantic_json_schema_extra_defs_refs_are_rewritten(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    Hand-written `#/$defs/Name` pointers in `json_schema_extra` are not affected
    by `ref_template`; the walker must still rewrite them, whether they appear as
    plain string values or as strings inside lists.
    """
    app = get_app()

    class Child(BaseModel):
        value: int

    class Parent(BaseModel):
        child: Child

        model_config = {
            "json_schema_extra": {
                "x-example-ref": "#/$defs/Child",
                "x-example-list": ["#/$defs/Child", "plain string"],
                "x-nested": {"x-inner": "#/$defs/Child"},
            }
        }

    docs.register_schema_for_type(Parent)
    spec = serializer.to_obj(docs.generate_documentation(app))

    parent = spec["components"]["schemas"]["Parent"]
    assert parent["x-example-ref"] == "#/components/schemas/Child"
    assert parent["x-example-list"] == [
        "#/components/schemas/Child",
        "plain string",
    ]
    assert parent["x-nested"] == {"x-inner": "#/components/schemas/Child"}
    assert parent["properties"]["child"] == {"$ref": "#/components/schemas/Child"}
    assert "#/$defs/" not in json.dumps(spec)


@pytest.mark.skipif(PYDANTIC_VERSION < 2, reason="Requires Pydantic v2")
def test_pydantic_normalize_refs_rewrites_all_pointer_shapes():
    """
    Unit test for the walker: `$ref` keys, plain string values (such as
    discriminator.mapping entries), and strings inside lists are all rewritten;
    unrelated strings and other value types are left untouched.
    """
    handler = PydanticModelTypeHandler()
    schema = {
        "title": "Root",
        "type": "object",
        "required": ["details"],
        "properties": {
            "details": {
                "oneOf": [{"$ref": "#/$defs/A"}, {"$ref": "#/$defs/B"}],
                "discriminator": {
                    "propertyName": "type",
                    "mapping": {"a": "#/$defs/A", "b": "#/$defs/B"},
                },
                "default": None,
                "x-flag": True,
                "x-count": 3,
            }
        },
        "x-list": ["#/$defs/A", "not a ref", {"$ref": "#/$defs/B"}],
    }

    handler._normalize_dict_schema_replace_refs(schema)

    assert schema == {
        "title": "Root",
        "type": "object",
        "required": ["details"],
        "properties": {
            "details": {
                "oneOf": [
                    {"$ref": "#/components/schemas/A"},
                    {"$ref": "#/components/schemas/B"},
                ],
                "discriminator": {
                    "propertyName": "type",
                    "mapping": {
                        "a": "#/components/schemas/A",
                        "b": "#/components/schemas/B",
                    },
                },
                "default": None,
                "x-flag": True,
                "x-count": 3,
            }
        },
        "x-list": [
            "#/components/schemas/A",
            "not a ref",
            {"$ref": "#/components/schemas/B"},
        ],
    }


async def test_schema_registration(docs: OpenAPIHandler, serializer: Serializer):
    @docs.register(
        Schema(
            type=ValueType.OBJECT,
            required=["foo"],
            properties={
                "foo": Schema(
                    ValueType.INTEGER, minimum=10, maximum=100, nullable=False
                ),
                "ufo": Schema(
                    ValueType.STRING, min_length=5, max_length=10, nullable=False
                ),
            },
        )
    )
    class A: ...

    app = get_app()

    @app.router.route("/")
    def home() -> A: ...

    @docs(
        security=[
            SecurityInfo("basicAuth", []),
            SecurityInfo("bearerAuth", ["read:home", "write:home"]),
        ]
    )
    @app.router.route("/", methods=["POST"])
    def auth_home() -> A: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/A'
            operationId: home
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/A'
            operationId: auth_home
            security:
            -   basicAuth: []
            -   bearerAuth:
                - read:home
                - write:home
components:
    schemas:
        A:
            type: object
            required:
            - foo
            properties:
                foo:
                    type: integer
                    maximum: 100
                    minimum: 10
                    nullable: false
                ufo:
                    type: string
                    maxLength: 10
                    minLength: 5
                    nullable: false
tags: []
""".strip()


async def test_handles_ref_for_optional_type(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.route("/cats")
    def one() -> PaginatedSet[Cat]: ...

    @app.router.route("/cats/{cat_id}")
    def two(cat_id: int) -> Cat | None: ...

    @app.router.route("/cats_alt/{cat_id}")
    def three(cat_id: int) -> Cat: ...

    @app.router.route("/cats_value_pattern/{uuid:cat_id}")
    def four(cat_id: UUID) -> Cat: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /cats:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/PaginatedSetOfCat'
            operationId: one
    /cats/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
                '404':
                    description: Object not found
            operationId: two
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
    /cats_alt/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
            operationId: three
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: integer
                    format: int64
                    nullable: false
                description: ''
                required: true
    /cats_value_pattern/{cat_id}:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Cat'
            operationId: four
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: string
                    format: uuid
                    nullable: false
                description: ''
                required: true
components:
    schemas:
        Cat:
            type: object
            required:
            - id
            - name
            properties:
                id:
                    type: integer
                    format: int64
                    nullable: false
                name:
                    type: string
                    nullable: false
        PaginatedSetOfCat:
            type: object
            required:
            - items
            - total
            properties:
                items:
                    type: array
                    nullable: false
                    items:
                        $ref: '#/components/schemas/Cat'
                total:
                    type: integer
                    format: int64
                    nullable: false
tags: []
""".strip()


async def test_handles_from_form_docs(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()

    @app.router.post("/foo")
    def one(data: FromForm[CreateFooInput]) -> Foo: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /foo:
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Foo'
            operationId: one
            parameters: []
            requestBody:
                content:
                    multipart/form-data:
                        schema:
                            $ref: '#/components/schemas/CreateFooInput'
                    application/x-www-form-urlencoded:
                        schema:
                            $ref: '#/components/schemas/CreateFooInput'
                required: true
components:
    schemas:
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        CreateFooInput:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
tags: []
""".strip()


async def test_websockets_routes_are_ignored(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.post("/foo")
    def one(data: FromForm[CreateFooInput]) -> Foo: ...

    @app.router.ws("/ws")
    def websocket_route() -> None: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /foo:
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/Foo'
            operationId: one
            parameters: []
            requestBody:
                content:
                    multipart/form-data:
                        schema:
                            $ref: '#/components/schemas/CreateFooInput'
                    application/x-www-form-urlencoded:
                        schema:
                            $ref: '#/components/schemas/CreateFooInput'
                required: true
components:
    schemas:
        Foo:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
        CreateFooInput:
            type: object
            required:
            - a
            - b
            properties:
                a:
                    type: string
                    nullable: false
                b:
                    type: boolean
                    nullable: false
                level:
                    type: integer
                    nullable: true
                    enum:
                    - 1
                    - 2
                    - 3
tags: []
""".strip()


async def test_mount_oad_generation(serializer: Serializer):
    """
    Tests support for OAD generation of mounted apps, using the options:

    parent.mount_registry.auto_events = True
    parent.mount_registry.handle_docs = True
    """
    parent = Application(show_error_details=True)
    parent.mount_registry.auto_events = True
    parent.mount_registry.handle_docs = True

    docs = OpenAPIHandler(info=Info(title="Parent API", version="0.0.1"))
    docs.bind_app(parent)

    @dataclass
    class CreateCatInput:
        name: str
        email: str
        foo: int

    @dataclass
    class CreateDogInput:
        name: str
        email: str
        example: int

    @dataclass
    class CreateParrotInput:
        name: str
        email: str

    @parent.router.get("/")
    def a_home():
        """Parent root."""
        return "Hello, from the parent app - for information, navigate to /docs"

    @parent.router.get("/cats")
    def get_cats_conflicting():
        """Conflict! This will be overridden by the child app route!"""
        return "CONFLICT"

    child_1 = Application()

    @child_1.router.get("/")
    def get_cats():
        """Gets a list of cats."""
        return "Gets a list of cats."

    @child_1.router.post("/")
    def create_cat(data: CreateCatInput):
        """Creates a new cat."""
        return "Creates a new cat."

    @child_1.router.delete("/{cat_id}")
    def delete_cat(cat_id: str):
        """Deletes a cat by id."""
        return "Deletes a cat by id."

    child_2 = Application()

    @child_2.router.get("/")
    def get_dogs():
        """Gets a list of dogs."""
        return "Gets a list of dogs."

    @child_2.router.post("/")
    def create_dog(data: CreateDogInput):
        """Creates a new dog."""
        return "Creates a new dog."

    @child_2.router.delete("/{dog_id}")
    def delete_dog(dog_id: str):
        """Deletes a dog by id."""
        return "Deletes a dog by id."

    child_3 = Application()

    @child_3.router.get("/")
    def get_parrots():
        """Gets a list of parrots."""
        return "Gets a list of parrots"

    @child_3.router.post("/")
    def create_parrot(data: CreateParrotInput):
        """Creates a new parrot."""
        return "Creates a new parrot"

    @child_3.router.delete("/{parrot_id}")
    def delete_parrot(parrot_id: str):
        """Deletes a parrot by id."""
        return "Deletes a parrot by id."

    parent.mount("/cats", child_1)
    parent.mount("/dogs", child_2)
    parent.mount("/parrots", child_3)

    await parent.start()

    yaml = serializer.to_yaml(docs.generate_documentation(parent))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Parent API
    version: 0.0.1
paths:
    /:
        get:
            responses: {}
            summary: Parent root.
            description: Parent root.
            operationId: a_home
    /cats:
        get:
            responses: {}
            summary: Gets a list of cats.
            description: Gets a list of cats.
            operationId: get_cats
        post:
            responses: {}
            summary: Creates a new cat.
            description: Creates a new cat.
            operationId: create_cat
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateCatInput'
                required: true
    /cats/{cat_id}:
        delete:
            responses: {}
            summary: Deletes a cat by id.
            description: Deletes a cat by id.
            operationId: delete_cat
            parameters:
            -   name: cat_id
                in: path
                schema:
                    type: string
                    nullable: false
                description: ''
                required: true
    /dogs:
        get:
            responses: {}
            summary: Gets a list of dogs.
            description: Gets a list of dogs.
            operationId: get_dogs
        post:
            responses: {}
            summary: Creates a new dog.
            description: Creates a new dog.
            operationId: create_dog
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateDogInput'
                required: true
    /dogs/{dog_id}:
        delete:
            responses: {}
            summary: Deletes a dog by id.
            description: Deletes a dog by id.
            operationId: delete_dog
            parameters:
            -   name: dog_id
                in: path
                schema:
                    type: string
                    nullable: false
                description: ''
                required: true
    /parrots:
        get:
            responses: {}
            summary: Gets a list of parrots.
            description: Gets a list of parrots.
            operationId: get_parrots
        post:
            responses: {}
            summary: Creates a new parrot.
            description: Creates a new parrot.
            operationId: create_parrot
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/CreateParrotInput'
                required: true
    /parrots/{parrot_id}:
        delete:
            responses: {}
            summary: Deletes a parrot by id.
            description: Deletes a parrot by id.
            operationId: delete_parrot
            parameters:
            -   name: parrot_id
                in: path
                schema:
                    type: string
                    nullable: false
                description: ''
                required: true
components:
    schemas:
        CreateCatInput:
            type: object
            required:
            - name
            - email
            - foo
            properties:
                name:
                    type: string
                    nullable: false
                email:
                    type: string
                    nullable: false
                foo:
                    type: integer
                    format: int64
                    nullable: false
        CreateDogInput:
            type: object
            required:
            - name
            - email
            - example
            properties:
                name:
                    type: string
                    nullable: false
                email:
                    type: string
                    nullable: false
                example:
                    type: integer
                    format: int64
                    nullable: false
        CreateParrotInput:
            type: object
            required:
            - name
            - email
            properties:
                name:
                    type: string
                    nullable: false
                email:
                    type: string
                    nullable: false
tags: []
""".strip()


async def test_mount_oad_generation_sub_children(serializer: Serializer):
    """
    Tests support for OAD generation of mounted apps, using the options:

    parent.mount_registry.auto_events = True
    parent.mount_registry.handle_docs = True
    """
    parent = Application(show_error_details=True)
    parent.mount_registry.auto_events = True
    parent.mount_registry.handle_docs = True

    docs = OpenAPIHandler(
        info=Info(title="Parent API", version="0.0.1"),
        tags=[Tag(name="A Home")],
    )
    docs.bind_app(parent)

    @docs(tags=["A Home"])
    @parent.router.get("/")
    def a_home():
        """Parent root."""
        return "Hello, from the parent app - for information, navigate to /docs"

    child_1 = Application()
    child_2 = Application()
    child_3 = Application()

    @docs(tags=["Child z Home"])
    @child_1.router.get("/")
    def child_1_home():
        return "Child 1 home."

    @docs(tags=["Child y Home"])
    @child_2.router.get("/")
    def child_2_home():
        return "Child 2 home."

    @docs(tags=["Child x Home"])
    @child_3.router.get("/")
    def child_3_home():
        return "Child 3 home."

    child_1.mount_registry.auto_events = True
    child_1.mount_registry.handle_docs = True
    child_2.mount_registry.auto_events = True
    child_2.mount_registry.handle_docs = True

    parent.mount("/child-1", child_1)
    child_1.mount("/child-2", child_2)
    child_2.mount("/child-3", child_3)

    await parent.start()

    yaml = serializer.to_yaml(docs.generate_documentation(parent))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Parent API
    version: 0.0.1
paths:
    /:
        get:
            responses: {}
            tags:
            - A Home
            summary: Parent root.
            description: Parent root.
            operationId: a_home
    /child-1:
        get:
            responses: {}
            tags:
            - Child z Home
            operationId: child_1_home
    /child-1/child-2:
        get:
            responses: {}
            tags:
            - Child y Home
            operationId: child_2_home
    /child-1/child-2/child-3:
        get:
            responses: {}
            tags:
            - Child x Home
            operationId: child_3_home
components: {}
tags:
-   name: A Home
""".strip()


async def test_sorting_api_controllers_tags(serializer: Serializer):
    app = get_app()
    get = app.controllers_router.get
    post = app.controllers_router.post

    docs = OpenAPIHandler(
        info=Info(
            title="Example API",
            version="0.0.1",
        ),
        security_schemes={
            "basicAuth": HTTPSecurity(
                scheme="basic",
                description="Basic Auth",
            ),
            "bearerAuth": HTTPSecurity(
                scheme="bearer",
                description="Bearer Auth",
            ),
            "apiKeyAuth": APIKeySecurity(
                in_=ParameterLocation.HEADER,
                name="X-API-Key",
                description="API Key Auth",
            ),
            "openID": OpenIdConnectSecurity(
                open_id_connect_url="https://example.com",
                description="OIDC Auth",
            ),
            "oauth2": OAuth2Security(
                flows=OAuthFlows(
                    implicit=OAuthFlow(
                        authorization_url="https://example.com/oauth2/authorize",
                        token_url="https://example.com/oauth2/token",
                        refresh_url="https://example.com/oauth2/refresh",
                        scopes={
                            "read:cats": "Read your cats",
                            "write:cats": "Write your cats",
                        },
                    )
                ),
                description="OAuth2 Auth",
            ),
        },
    )
    docs.bind_app(app)

    @dataclass
    class Cat:
        pass

    @dataclass
    class Dog:
        pass

    @dataclass
    class Parrot:
        pass

    class Parrots(APIController):
        @get()
        def get_parrots(self) -> list[Parrot]:
            """Return the list of configured Parrots."""

        @post()
        def create_parrot(self, parrot: Parrot) -> None:
            """Add a Parrot to the system."""

    class Dogs(APIController):
        @get()
        def get_dogs(self) -> list[Dog]:
            """Return the list of configured dogs."""

        @post()
        def create_dog(self, dog: Dog) -> None:
            """Add a Dog to the system."""

    class Cats(APIController):
        @get()
        def get_cats(self) -> list[Cat]:
            """Return the list of configured cats."""

        @post()
        def create_cat(self, cat: Cat) -> None:
            """Add a Cat to the system."""

    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example API
    version: 0.0.1
paths:
    /api/parrots:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                type: array
                                nullable: false
                                items:
                                    $ref: '#/components/schemas/Parrot'
            tags:
            - Parrots
            summary: Return the list of configured Parrots.
            description: Return the list of configured Parrots.
            operationId: get_parrots
            parameters: []
        post:
            responses:
                '204':
                    description: Success response
            tags:
            - Parrots
            summary: Add a Parrot to the system.
            description: Add a Parrot to the system.
            operationId: create_parrot
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/Parrot'
                required: true
    /api/dogs:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                type: array
                                nullable: false
                                items:
                                    $ref: '#/components/schemas/Dog'
            tags:
            - Dogs
            summary: Return the list of configured dogs.
            description: Return the list of configured dogs.
            operationId: get_dogs
            parameters: []
        post:
            responses:
                '204':
                    description: Success response
            tags:
            - Dogs
            summary: Add a Dog to the system.
            description: Add a Dog to the system.
            operationId: create_dog
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/Dog'
                required: true
    /api/cats:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                type: array
                                nullable: false
                                items:
                                    $ref: '#/components/schemas/Cat'
            tags:
            - Cats
            summary: Return the list of configured cats.
            description: Return the list of configured cats.
            operationId: get_cats
            parameters: []
        post:
            responses:
                '204':
                    description: Success response
            tags:
            - Cats
            summary: Add a Cat to the system.
            description: Add a Cat to the system.
            operationId: create_cat
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/Cat'
                required: true
components:
    schemas:
        Parrot:
            type: object
            properties: {}
        Dog:
            type: object
            properties: {}
        Cat:
            type: object
            properties: {}
    securitySchemes:
        basicAuth:
            scheme: basic
            type: http
            description: Basic Auth
        bearerAuth:
            scheme: bearer
            type: http
            description: Bearer Auth
        apiKeyAuth:
            name: X-API-Key
            in: header
            type: apiKey
            description: API Key Auth
        openID:
            openIdConnectUrl: https://example.com
            type: openIdConnect
            description: OIDC Auth
        oauth2:
            flows:
                implicit:
                    scopes:
                        read:cats: Read your cats
                        write:cats: Write your cats
                    authorizationUrl: https://example.com/oauth2/authorize
                    tokenUrl: https://example.com/oauth2/token
                    refreshUrl: https://example.com/oauth2/refresh
            type: oauth2
            description: OAuth2 Auth
tags:
-   name: Cats
-   name: Dogs
-   name: Parrots
""".strip()


@dataclass
class A:
    a_prop: int


@dataclass
class B:
    b_prop: str


@dataclass
class C:
    c_prop: str


@dataclass
class D:
    d_prop: float


@dataclass
class E:
    e_prop: int


@dataclass
class F:
    f_prop: str
    f_prop2: A


@dataclass
class AnyOfTestClass:
    sub_prop: Union[A, B, C]


@dataclass
class AnyOfResponseTestClass:
    data: Union[D, E, F]


class APyd(BaseModel):
    a_prop: int


class BPyd(BaseModel):
    b_prop: str


class CPyd(BaseModel):
    c_prop: str


class DPyd(BaseModel):
    d_prop: float


class EPyd(BaseModel):
    e_prop: int


class FPyd(BaseModel):
    f_prop: str
    f_prop2: APyd


class AnyOfTestClassPyd(BaseModel):
    sub_prop: APyd | BPyd | CPyd


class AnyOfResponseTestClassPyd(BaseModel):
    data: DPyd | EPyd | FPyd


async def test_any_of_dataclasses(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()
    docs.bind_app(app)

    @app.router.post("/one")
    def one(data: AnyOfTestClass) -> AnyOfResponseTestClass: ...

    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    expected_fragments = [
        """
    /one:
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/AnyOfResponseTestClass'
            operationId: one
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/AnyOfTestClass'
                required: true
        """,
        """
        D:
            type: object
            required:
            - d_prop
            properties:
                d_prop:
                    type: number
                    format: float
                    nullable: false
        """,
        """
        UnionOfDAndEAndF:
            type: object
            anyOf:
            -   $ref: '#/components/schemas/D'
            -   $ref: '#/components/schemas/E'
            -   $ref: '#/components/schemas/F'
        """,
        """
        AnyOfResponseTestClass:
            type: object
            properties:
                data:
                    $ref: '#/components/schemas/UnionOfDAndEAndF'
        """,
        """
        UnionOfAAndBAndC:
            type: object
            anyOf:
            -   $ref: '#/components/schemas/A'
            -   $ref: '#/components/schemas/B'
            -   $ref: '#/components/schemas/C'
        """,
    ]

    for fragment in expected_fragments:
        assert fragment.strip() in yaml


async def test_any_of_pydantic_models(docs: OpenAPIHandler, serializer: Serializer):
    app = get_app()
    docs.bind_app(app)

    @app.router.post("/one")
    def one(data: AnyOfTestClassPyd) -> AnyOfResponseTestClassPyd: ...

    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    expected_fragments = [
        """
openapi: 3.1.0
info:
    title: Example
    version: 0.0.1
paths:
    /one:
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/AnyOfResponseTestClassPyd'
            operationId: one
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/AnyOfTestClassPyd'
                required: true
components:
    schemas:
        APyd:
            properties:
                a_prop:
                    title: A Prop
                    type: integer
            required:
            - a_prop
            title: APyd
            type: object
        DPyd:
            properties:
                d_prop:
                    title: D Prop
                    type: number
            required:
            - d_prop
            title: DPyd
            type: object
        EPyd:
            properties:
                e_prop:
                    title: E Prop
                    type: integer
            required:
            - e_prop
            title: EPyd
            type: object
        FPyd:
            properties:
                f_prop:
                    title: F Prop
                    type: string
                f_prop2:
                    $ref: '#/components/schemas/APyd'
            required:
            - f_prop
            - f_prop2
            title: FPyd
            type: object
        AnyOfResponseTestClassPyd:
            properties:
                data:
                    anyOf:
                    -   $ref: '#/components/schemas/DPyd'
                    -   $ref: '#/components/schemas/EPyd'
                    -   $ref: '#/components/schemas/FPyd'
                    title: Data
            required:
            - data
            title: AnyOfResponseTestClassPyd
            type: object
        BPyd:
            properties:
                b_prop:
                    title: B Prop
                    type: string
            required:
            - b_prop
            title: BPyd
            type: object
        CPyd:
            properties:
                c_prop:
                    title: C Prop
                    type: string
            required:
            - c_prop
            title: CPyd
            type: object
        AnyOfTestClassPyd:
            properties:
                sub_prop:
                    anyOf:
                    -   $ref: '#/components/schemas/APyd'
                    -   $ref: '#/components/schemas/BPyd'
                    -   $ref: '#/components/schemas/CPyd'
                    title: Sub Prop
            required:
            - sub_prop
            title: AnyOfTestClassPyd
            type: object
tags: []
        """.strip(),
    ]

    if PYDANTIC_VERSION == 1:
        expected_fragments = [
            """
    /one:
        post:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                $ref: '#/components/schemas/AnyOfResponseTestClassPyd'
            operationId: one
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/AnyOfTestClassPyd'
                required: true
            """,
            """
components:
    schemas:
        DPyd:
            title: DPyd
            type: object
            properties:
                d_prop:
                    title: D Prop
                    type: number
            required:
            - d_prop
        EPyd:
            title: EPyd
            type: object
            properties:
                e_prop:
                    title: E Prop
                    type: integer
            required:
            - e_prop
        APyd:
            title: APyd
            type: object
            properties:
                a_prop:
                    title: A Prop
                    type: integer
            required:
            - a_prop
        FPyd:
            title: FPyd
            type: object
            properties:
                f_prop:
                    title: F Prop
                    type: string
                f_prop2:
                    $ref: '#/components/schemas/APyd'
            required:
            - f_prop
            - f_prop2
        AnyOfResponseTestClassPyd:
            title: AnyOfResponseTestClassPyd
            type: object
            properties:
                data:
                    title: Data
                    anyOf:
                    -   $ref: '#/components/schemas/DPyd'
                    -   $ref: '#/components/schemas/EPyd'
                    -   $ref: '#/components/schemas/FPyd'
            required:
            - data
        BPyd:
            title: BPyd
            type: object
            properties:
                b_prop:
                    title: B Prop
                    type: string
            required:
            - b_prop
        CPyd:
            title: CPyd
            type: object
            properties:
                c_prop:
                    title: C Prop
                    type: string
            required:
            - c_prop
        AnyOfTestClassPyd:
            title: AnyOfTestClassPyd
            type: object
            properties:
                sub_prop:
                    title: Sub Prop
                    anyOf:
                    -   $ref: '#/components/schemas/APyd'
                    -   $ref: '#/components/schemas/BPyd'
                    -   $ref: '#/components/schemas/CPyd'
            required:
            - sub_prop
            """,
        ]

    for fragment in expected_fragments:
        assert fragment.strip() in yaml


@pytest.mark.parametrize(
    "name,programming_result,descriptive_result",
    [
        ("Example[Cat]", "Example_Cat", "ExampleOfCat"),
        ("Union[A, B, C]", "Union_A_B_C", "UnionOfAAndBAndC"),
        ("List[Union[A, B, C]]", "List_Union_A_B_C", "ListOfUnionOfAAndBAndC"),
        ("Dict[str, int]", "Dict_str_int", "DictOfstrAndint"),
        ("dict[str, str]", "dict_str_str", "dictOfstrAndstr"),
        ("A | B | C", "A_Or_B_Or_C", "AOrBOrC"),
        ("list[A | B | C]", "list_A_Or_B_Or_C", "listOfAOrBOrC"),
    ],
)
def test_serializer_naming_styles(name, programming_result, descriptive_result):
    # Programming style
    programming_serializer = DefaultSerializer(programming_names=True)
    assert programming_serializer.get_type_name_for_generic(name) == programming_result

    # Descriptive style (current default)
    descriptive_serializer = DefaultSerializer(programming_names=False)
    assert descriptive_serializer.get_type_name_for_generic(name) == descriptive_result


async def test_tags_decorator(serializer: Serializer):
    app = get_app()
    get = app.controllers_router.get
    post = app.controllers_router.post

    docs = OpenAPIHandler(
        info=Info(
            title="Example API",
            version="0.0.1",
        )
    )
    docs.bind_app(app)

    @dataclass
    class Parrot:
        pass

    @docs.tags("TagExample")
    class Parrots(APIController):
        @get()
        def get_parrots(self) -> list[Parrot]:
            """Return the list of configured Parrots."""
            ...

        @post()
        def create_parrot(self, parrot: Parrot) -> None:
            """Add a Parrot to the system."""

    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert yaml.strip() == """
openapi: 3.1.0
info:
    title: Example API
    version: 0.0.1
paths:
    /api/parrots:
        get:
            responses:
                '200':
                    description: Success response
                    content:
                        application/json:
                            schema:
                                type: array
                                nullable: false
                                items:
                                    $ref: '#/components/schemas/Parrot'
            tags:
            - TagExample
            summary: Return the list of configured Parrots.
            description: Return the list of configured Parrots.
            operationId: get_parrots
            parameters: []
        post:
            responses:
                '204':
                    description: Success response
            tags:
            - TagExample
            summary: Add a Parrot to the system.
            description: Add a Parrot to the system.
            operationId: create_parrot
            parameters: []
            requestBody:
                content:
                    application/json:
                        schema:
                            $ref: '#/components/schemas/Parrot'
                required: true
components:
    schemas:
        Parrot:
            type: object
            properties: {}
tags:
-   name: TagExample
""".strip()


async def test_handles_from_files_multipart_docs():
    """Test that FromFiles parameter generates proper multipart/form-data documentation."""
    app = get_app()

    @app.router.post("/upload")
    async def upload_file(files: FromFiles):
        """Upload endpoint with files."""
        ...

    docs = OpenAPIHandler(info=Info(title="Test API", version="0.0.1"))
    docs.bind_app(app)
    await app.start()

    serializer = DefaultSerializer()
    text = serializer.to_yaml(docs.generate_documentation(app))

    # Verify the endpoint is documented
    assert "/upload" in text
    assert "post:" in text

    # Verify multipart/form-data is used
    assert "multipart/form-data:" in text

    # Verify files is defined as array of binary
    assert "type: array" in text
    assert "format: binary" in text


async def test_handles_from_text_docs():
    """Test that FromText parameter generates proper text/plain documentation."""
    app = get_app()

    @app.router.post("/submit")
    async def submit_text(text: FromText):
        """Submit endpoint with text."""
        ...

    docs = OpenAPIHandler(info=Info(title="Test API", version="0.0.1"))
    docs.bind_app(app)
    await app.start()

    serializer = DefaultSerializer()
    yaml_text = serializer.to_yaml(docs.generate_documentation(app))

    # Verify the endpoint is documented
    assert "/submit" in yaml_text
    assert "post:" in yaml_text

    # Verify text/plain is used
    assert "text/plain:" in yaml_text

    # Verify the schema is a string
    assert "type: string" in yaml_text


async def test_handles_from_multipart_with_complex_type():
    """Test that FromForm with complex types generates proper documentation."""
    app = get_app()

    @dataclass
    class Address:
        street: str
        city: str

    @dataclass
    class UploadData:
        id: UUID
        addresses: list[Address]
        profile_image: bytes

    @app.router.post("/upload")
    async def upload_item(data: FromForm[UploadData]):
        """Upload endpoint with complex multipart data."""
        ...

    docs = OpenAPIHandler(info=Info(title="Test API", version="0.0.1"))
    docs.bind_app(app)
    await app.start()

    serializer = DefaultSerializer()
    yaml_text = serializer.to_yaml(docs.generate_documentation(app))

    # Verify the endpoint is documented
    assert "/upload" in yaml_text
    assert "post:" in yaml_text

    # Verify multipart/form-data is used (not form-data with semicolon)
    assert "multipart/form-data:" in yaml_text

    # Verify the schema includes the fields
    assert "id:" in yaml_text
    assert "format: uuid" in yaml_text
    assert "addresses:" in yaml_text
    assert "profile_image:" in yaml_text or "profileImage:" in yaml_text

    # Verify bytes field is rendered as binary
    assert "format: binary" in yaml_text


async def test_handles_filedata_as_body_parameter():
    """Test that FileBuffer as a body parameter generates proper multipart/form-data documentation."""
    app = get_app()

    @app.router.post("/upload-single")
    async def upload_single_file(file: FileBuffer):
        """Upload a single file using FileBuffer."""
        ...

    docs = OpenAPIHandler(info=Info(title="Test API", version="0.0.1"))
    docs.bind_app(app)
    await app.start()

    serializer = DefaultSerializer()
    yaml_text = serializer.to_yaml(docs.generate_documentation(app))

    # Verify the endpoint is documented
    assert "/upload-single" in yaml_text
    assert "post:" in yaml_text

    # Verify multipart/form-data is used
    assert "multipart/form-data:" in yaml_text

    # Verify the schema is for a binary file
    assert "type: string" in yaml_text
    assert "format: binary" in yaml_text


async def test_handles_list_of_filedata_as_body_parameter():
    """Test that list[FileBuffer] as a body parameter generates proper multipart/form-data documentation."""
    app = get_app()

    @app.router.post("/upload-multiple")
    async def upload_multiple_files(files: list[FileBuffer]):
        """Upload multiple files using list[FileBuffer]."""
        ...

    docs = OpenAPIHandler(info=Info(title="Test API", version="0.0.1"))
    docs.bind_app(app)
    await app.start()

    serializer = DefaultSerializer()
    yaml_text = serializer.to_yaml(docs.generate_documentation(app))

    # Verify the endpoint is documented
    assert "/upload-multiple" in yaml_text
    assert "post:" in yaml_text

    # Verify multipart/form-data is used
    assert "multipart/form-data:" in yaml_text

    # Verify the schema is for an array of binary files
    assert "type: array" in yaml_text
    assert "format: binary" in yaml_text


async def test_filedata_schema_generation():
    """Test that FileBuffer type generates correct OpenAPI schema."""
    docs = OpenAPIHandler(info=Info(title="Test API", version="0.0.1"))

    # Test single FileBuffer schema
    schema = docs.get_schema_by_type(FileBuffer)
    assert schema.type == ValueType.STRING
    assert schema.format == ValueFormat.BINARY

    # Test list[FileBuffer] schema
    list_schema = docs.get_schema_by_type(list[FileBuffer])
    assert list_schema.type == ValueType.ARRAY
    assert list_schema.items.type == ValueType.STRING
    assert list_schema.items.format == ValueFormat.BINARY


# ---------------------------------------------------------------------------
# Tests for save_spec / spec_file (PYTHONOPTIMIZE=2 support)
# ---------------------------------------------------------------------------


def test_save_spec_raises_if_not_built():
    """save_spec raises RuntimeError when called before the app has started."""
    docs = OpenAPIHandler(info=Info("Test API", "0.0.1"))
    with pytest.raises(RuntimeError, match="not been built yet"):
        docs.save_spec("/tmp/openapi.json")


async def test_save_spec_writes_both_formats(tmp_path):
    """save_spec always writes both a .json and a .yaml file."""
    import json as _json

    app = Application()

    @app.router.get("/hello")
    async def hello():
        """Returns a greeting."""
        return "Hello"

    docs = OpenAPIHandler(info=Info("Test API", "0.0.1"))
    docs.bind_app(app)
    await app.start()

    destination = str(tmp_path / "openapi.json")
    docs.save_spec(destination)

    json_path = tmp_path / "openapi.json"
    yaml_path = tmp_path / "openapi.yaml"

    assert json_path.exists(), "JSON spec file should be written"
    assert yaml_path.exists(), "YAML spec file should be written"

    # Both files should be valid and contain the /hello path
    data = _json.loads(json_path.read_bytes())
    assert "/hello" in data["paths"]

    yaml_text = yaml_path.read_text()
    assert "/hello" in yaml_text


async def test_save_spec_yaml_destination_writes_both_formats(tmp_path):
    """save_spec writes both formats even when destination has .yaml extension."""
    app = Application()

    @app.router.get("/ping")
    async def ping():
        return "pong"

    docs = OpenAPIHandler(info=Info("Test API", "0.0.1"))
    docs.bind_app(app)
    await app.start()

    destination = str(tmp_path / "openapi.yaml")
    docs.save_spec(destination)

    assert (tmp_path / "openapi.yaml").exists()
    assert (tmp_path / "openapi.json").exists()


async def test_spec_file_loads_json_on_build_docs(tmp_path):
    """When spec_file is set, build_docs loads the spec from disk."""
    import json as _json

    # Step 1: build and bake the spec
    app_bake = Application()

    @app_bake.router.get("/cats")
    async def get_cats():
        return []

    docs_bake = OpenAPIHandler(info=Info("Cats API", "1.0.0"))
    docs_bake.bind_app(app_bake)
    await app_bake.start()
    docs_bake.save_spec(str(tmp_path / "openapi.json"))

    # Step 2: load the spec at "runtime" via spec_file=
    app_runtime = Application()
    docs_runtime = OpenAPIHandler(
        info=Info("Cats API", "1.0.0"),
        spec_file=str(tmp_path / "openapi.json"),
    )
    docs_runtime.bind_app(app_runtime)
    await app_runtime.start()

    # The loaded JSON should match what was baked
    loaded = _json.loads(docs_runtime._json_docs)
    assert "/cats" in loaded["paths"]

    # The YAML variant should also be populated
    assert b"/cats" in docs_runtime._yaml_docs


async def test_spec_file_loads_yaml_on_build_docs(tmp_path):
    """When spec_file points to a .yaml file, build_docs loads both formats."""
    import json as _json

    app_bake = Application()

    @app_bake.router.get("/dogs")
    async def get_dogs():
        return []

    docs_bake = OpenAPIHandler(info=Info("Dogs API", "1.0.0"))
    docs_bake.bind_app(app_bake)
    await app_bake.start()
    docs_bake.save_spec(str(tmp_path / "openapi.yaml"))

    app_runtime = Application()
    docs_runtime = OpenAPIHandler(
        info=Info("Dogs API", "1.0.0"),
        spec_file=str(tmp_path / "openapi.yaml"),
    )
    docs_runtime.bind_app(app_runtime)
    await app_runtime.start()

    loaded = _json.loads(docs_runtime._json_docs)
    assert "/dogs" in loaded["paths"]

    assert b"/dogs" in docs_runtime._yaml_docs


def test_get_spec_file_paths_json_extension():
    docs = OpenAPIHandler(info=Info("Test", "0.0.1"))
    json_path, yaml_path = docs._get_spec_file_paths("/tmp/spec/openapi.json")
    assert json_path == "/tmp/spec/openapi.json"
    assert yaml_path == "/tmp/spec/openapi.yaml"


def test_get_spec_file_paths_yaml_extension():
    docs = OpenAPIHandler(info=Info("Test", "0.0.1"))
    json_path, yaml_path = docs._get_spec_file_paths("/tmp/spec/openapi.yaml")
    assert json_path == "/tmp/spec/openapi.json"
    assert yaml_path == "/tmp/spec/openapi.yaml"


def test_get_spec_file_paths_yml_extension():
    docs = OpenAPIHandler(info=Info("Test", "0.0.1"))
    json_path, yaml_path = docs._get_spec_file_paths("/tmp/spec/openapi.yml")
    assert json_path == "/tmp/spec/openapi.json"
    assert yaml_path == "/tmp/spec/openapi.yml"


def test_get_spec_file_paths_no_extension():
    docs = OpenAPIHandler(info=Info("Test", "0.0.1"))
    json_path, yaml_path = docs._get_spec_file_paths("/tmp/spec/openapi")
    assert json_path == "/tmp/spec/openapi.json"
    assert yaml_path == "/tmp/spec/openapi.yaml"


async def test_app_spec_file_env_var_is_used_when_set(tmp_path, monkeypatch):
    """When APP_SPEC_FILE env var is set, build_docs loads from that file."""
    import json as _json

    # Bake a spec first
    app_bake = Application()

    @app_bake.router.get("/birds")
    async def get_birds():
        return []

    docs_bake = OpenAPIHandler(info=Info("Birds API", "1.0.0"))
    docs_bake.bind_app(app_bake)
    await app_bake.start()
    docs_bake.save_spec(str(tmp_path / "openapi.json"))

    # Now simulate what a deploy environment looks like: no spec_file kwarg,
    # only the env var is set.
    monkeypatch.setenv("APP_SPEC_FILE", str(tmp_path / "openapi.json"))

    app_runtime = Application()
    docs_runtime = OpenAPIHandler(info=Info("Birds API", "1.0.0"))
    docs_runtime.bind_app(app_runtime)
    await app_runtime.start()

    loaded = _json.loads(docs_runtime._json_docs)
    assert "/birds" in loaded["paths"]
    assert b"/birds" in docs_runtime._yaml_docs


async def test_app_spec_file_env_var_not_set_generates_spec(monkeypatch):
    """When APP_SPEC_FILE is not set, the spec is generated normally."""
    monkeypatch.delenv("APP_SPEC_FILE", raising=False)

    app = Application()

    @app.router.get("/fish")
    async def get_fish():
        return []

    docs = OpenAPIHandler(info=Info("Fish API", "1.0.0"))
    docs.bind_app(app)
    await app.start()

    import json as _json

    loaded = _json.loads(docs._json_docs)
    assert "/fish" in loaded["paths"]


async def test_spec_file_auto_saves_on_first_start(tmp_path, monkeypatch):
    """When spec_file is set but files don't exist yet, the spec is generated,
    saved to disk, and subsequent startups load from the saved files."""
    import json as _json

    monkeypatch.delenv("APP_SPEC_FILE", raising=False)

    spec_path = str(tmp_path / "openapi.json")

    # First startup: files don't exist yet → generate and auto-save
    app_first = Application()

    @app_first.router.get("/frogs")
    async def get_frogs():
        return []

    docs_first = OpenAPIHandler(info=Info("Frogs API", "1.0.0"), spec_file=spec_path)
    docs_first.bind_app(app_first)
    await app_first.start()

    assert (tmp_path / "openapi.json").exists(), "JSON spec should be auto-saved"
    assert (tmp_path / "openapi.yaml").exists(), "YAML spec should be auto-saved"
    assert "/frogs" in _json.loads(docs_first._json_docs)["paths"]

    # Second startup: files exist → loaded from disk, generation is skipped
    app_second = Application()
    docs_second = OpenAPIHandler(info=Info("Frogs API", "1.0.0"), spec_file=spec_path)
    docs_second.bind_app(app_second)
    await app_second.start()

    assert "/frogs" in _json.loads(docs_second._json_docs)["paths"]
    assert b"/frogs" in docs_second._yaml_docs


async def test_spec_file_env_var_auto_saves_on_first_start(tmp_path, monkeypatch):
    """APP_SPEC_FILE pointing to a non-existent file causes auto-save on first start."""
    import json as _json

    spec_path = str(tmp_path / "openapi.json")
    monkeypatch.setenv("APP_SPEC_FILE", spec_path)

    app = Application()

    @app.router.get("/foxes")
    async def get_foxes():
        return []

    docs = OpenAPIHandler(info=Info("Foxes API", "1.0.0"))
    docs.bind_app(app)
    await app.start()

    assert (tmp_path / "openapi.json").exists()
    assert (tmp_path / "openapi.yaml").exists()
    assert "/foxes" in _json.loads(docs._json_docs)["paths"]


# region MultiFormatBodyBinder OpenAPI tests


async def test_multi_format_union_body_generates_all_content_types(
    docs: OpenAPIHandler, serializer: Serializer
):
    """Union annotation FromJSON[T] | FromForm[T] should document all content types."""
    from blacksheep.server.bindings import FromJSON

    app = get_app()

    @app.router.post("/items")
    def create_item(
        data: FromJSON[CreateFooInput] | FromForm[CreateFooInput],
    ) -> Foo: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert "application/json:" in yaml
    assert "multipart/form-data:" in yaml
    assert "application/x-www-form-urlencoded:" in yaml
    # All three content types reference the same schema
    assert yaml.count("$ref: '#/components/schemas/CreateFooInput'") == 3
    assert "required: true" in yaml


async def test_from_body_generates_json_and_form_content_types(
    docs: OpenAPIHandler, serializer: Serializer, monkeypatch
):
    """FromBody[T] should document both JSON and form content types."""
    from blacksheep.server.bindings import (
        FormBinder,
        FromBody,
        FromBodyBinder,
        JSONBinder,
    )

    monkeypatch.setattr(FromBodyBinder, "binder_types", [JSONBinder, FormBinder])

    app = get_app()

    @app.router.post("/items")
    def create_item(data: FromBody[CreateFooInput]) -> Foo: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert "application/json:" in yaml
    assert "multipart/form-data:" in yaml
    assert "application/x-www-form-urlencoded:" in yaml
    assert yaml.count("$ref: '#/components/schemas/CreateFooInput'") == 3
    assert "required: true" in yaml


async def test_optional_union_body_generates_not_required(
    docs: OpenAPIHandler, serializer: Serializer
):
    """FromJSON[T] | FromForm[T] | None should emit required: false."""
    from blacksheep.server.bindings import FromJSON

    app = get_app()

    @app.router.post("/items")
    def create_item(
        data: FromJSON[CreateFooInput] | FromForm[CreateFooInput] | None,
    ) -> Foo: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert "application/json:" in yaml
    assert "required: false" in yaml


async def test_xml_body_binder_generates_xml_content_types(
    docs: OpenAPIHandler, serializer: Serializer
):
    """FromXML[T] should document application/xml and text/xml content types."""
    from blacksheep.server.bindings import FromXML

    app = get_app()

    @app.router.post("/items")
    def create_item(data: FromXML[CreateFooInput]) -> Foo: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert "application/xml:" in yaml
    assert "text/xml:" in yaml
    assert "$ref: '#/components/schemas/CreateFooInput'" in yaml


async def test_json_xml_union_generates_all_content_types(
    docs: OpenAPIHandler, serializer: Serializer
):
    """FromJSON[T] | FromXML[T] should document both JSON and XML content types."""
    from blacksheep.server.bindings import FromJSON, FromXML

    app = get_app()

    @app.router.post("/items")
    def create_item(
        data: FromJSON[CreateFooInput] | FromXML[CreateFooInput],
    ) -> Foo: ...

    docs.bind_app(app)
    await app.start()

    yaml = serializer.to_yaml(docs.generate_documentation(app))

    assert "application/json:" in yaml
    assert "application/xml:" in yaml
    assert "text/xml:" in yaml
    assert yaml.count("$ref: '#/components/schemas/CreateFooInput'") == 3


# endregion


# region SSE / async-generator return types


async def test_sse_async_iterable_does_not_crash_openapi(
    docs: OpenAPIHandler, serializer: Serializer
):
    """AsyncIterable[ServerSentEvent] return type must not crash the OpenAPI generator."""
    from blacksheep.server.controllers import Controller
    from blacksheep.server.sse import ServerSentEvent

    app = get_app()

    class Home(Controller):
        @app.router.get("/events")
        async def events(self) -> AsyncIterable[ServerSentEvent]:
            yield ServerSentEvent({"msg": "hello"})

    docs.bind_app(app)
    await app.start()

    # Must not raise
    docs.generate_documentation(app)


@pytest.mark.parametrize(
    "return_type",
    [
        AsyncIterable[int],
        AsyncIterator[int],
        AsyncGenerator[int, None],
    ],
)
def test_get_schema_by_type_does_not_crash_for_async_iterables(
    docs: OpenAPIHandler, return_type
):
    """get_schema_by_type must not raise for async iterable generics (issue #674)."""
    # Should not raise AttributeError
    docs.get_schema_by_type(return_type)


async def test_sse_openapi_31_content_type(docs: OpenAPIHandler):
    from blacksheep.server.sse import ServerSentEvent

    app = get_app()

    @app.router.get("/events")
    async def events() -> AsyncIterable[ServerSentEvent[Foo]]:
        yield ServerSentEvent({"msg": "hello"})

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    content = spec.paths["/events"].get.responses["200"].content
    assert content == {"text/event-stream": MediaType(Schema(type=ValueType.STRING))}


async def test_sse_openapi_32_item_schema(serializer: Serializer):
    from blacksheep.server.sse import ServerSentEvent

    app = get_app()
    docs = OpenAPIHandler(info=Info("Parrot API", "0.0.1"), openapi_version="3.2.0")

    @dataclass
    class Progress:
        percent: int

    @app.router.get("/progress")
    async def progress() -> AsyncIterable[ServerSentEvent[Progress]]:
        yield ServerSentEvent(Progress(50))

    @docs(
        responses={
            200: ResponseInfo(
                "Named events",
                content=[
                    ContentInfo(events={"progress": Progress}),
                ],
            )
        }
    )
    @app.router.get("/named")
    async def named() -> AsyncIterable[ServerSentEvent]:
        yield ServerSentEvent(Progress(50), event="progress")

    docs.bind_app(app)
    await app.start()

    paths = serializer.to_obj(docs.generate_documentation(app))["paths"]
    data = {
        "type": "string",
        "contentMediaType": "application/json",
        "contentSchema": {"$ref": "#/components/schemas/Progress"},
    }
    assert paths["/progress"]["get"]["responses"]["200"]["content"] == {
        "text/event-stream": {
            "itemSchema": {
                "type": "object",
                "required": ["data"],
                "properties": {
                    "data": data,
                    "event": {"type": "string"},
                    "id": {"type": "string"},
                    "retry": {"type": "integer", "minimum": 0},
                },
            }
        }
    }
    assert paths["/named"]["get"]["responses"]["200"]["content"] == {
        "text/event-stream": {
            "itemSchema": {
                "oneOf": [
                    {
                        "type": "object",
                        "title": "progress",
                        "required": ["data", "event"],
                        "properties": {
                            "data": data,
                            "event": {"const": "progress"},
                            "id": {"type": "string"},
                            "retry": {"type": "integer", "minimum": 0},
                        },
                    }
                ]
            }
        }
    }


def test_openapi_32_optional_and_union_types(serializer: Serializer):
    docs = OpenAPIHandler(info=Info("Parrot API", "0.0.1"), openapi_version="3.2.0")

    @dataclass
    class Example:
        a: str | None
        b: A | None
        c: Union[int, str, None]
        d: A | None

    docs.register_schema_for_type(Example)

    schemas = serializer.to_obj(docs.components)["schemas"]
    assert schemas["Example"]["properties"] == {
        "a": {"anyOf": [{"type": "string"}, {"type": "null"}]},
        "b": {"anyOf": [{"$ref": "#/components/schemas/A"}, {"type": "null"}]},
        "c": {"$ref": "#/components/schemas/UnionOfintAndstrAndNoneType"},
        "d": {"anyOf": [{"$ref": "#/components/schemas/A"}, {"type": "null"}]},
    }
    assert schemas["UnionOfintAndstrAndNoneType"] == {
        "anyOf": [
            {"type": "integer", "format": "int64"},
            {"type": "string"},
            {"type": "null"},
        ]
    }


async def test_openapi_32_query_and_additional_operations():
    app = get_app()
    docs = OpenAPIHandler(info=Info("Parrot API", "0.0.1"), openapi_version="3.2.0")

    @docs(tags=["Files"])
    @app.router.query("/files")
    def search_files(): ...

    @docs(tags=["Admin"])
    @app.router.route("/files", methods=["COPY"])
    def copy_files(): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    path_item = spec.paths["/files"]
    assert path_item.query.operation_id == "search_files"
    assert path_item.additional_operations["COPY"].operation_id == "copy_files"
    assert [tag.name for tag in spec.tags] == ["Admin", "Files"]


# endregion


# region multipart/form-data file upload documentation


@dataclass
class UploadMeta:
    title: str
    tags: list[str] | None = None


def _get_multipart_schema(spec, path: str, method: str = "post") -> Schema:
    operation = getattr(spec.paths[path], method)
    assert operation.request_body is not None
    content = operation.request_body.content
    assert list(content.keys()) == ["multipart/form-data"]
    return content["multipart/form-data"].schema


def _assert_binary_item(schema: Schema) -> None:
    assert schema.type == ValueType.STRING
    assert schema.format == ValueFormat.BINARY
    assert schema.content_media_type == "application/octet-stream"


def test_binary_schema_for_file_buffer_and_bytes(docs: OpenAPIHandler):
    _assert_binary_item(docs.get_schema_by_type(FileBuffer))
    _assert_binary_item(docs.get_schema_by_type(bytes))


async def test_from_files_any_name_is_object_with_array_property(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    FromFiles must be documented as a multipart/form-data object schema, with one
    array property named after the handler parameter, whose items carry both the
    OAS 3.0 (format: binary) and OAS 3.1 (contentMediaType) markers.
    """
    app = get_app()

    @app.router.post("/upload")
    async def upload(attachments: FromFiles): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.type == ValueType.OBJECT
    assert schema.required == ["attachments"]
    assert list(schema.properties.keys()) == ["attachments"]
    attachments = schema.properties["attachments"]
    assert attachments.type == ValueType.ARRAY
    _assert_binary_item(attachments.items)
    assert spec.paths["/upload"].post.request_body.required is True

    # no parameters must be generated for the files
    assert not spec.paths["/upload"].post.parameters
    assert spec.components.parameters is None

    yaml = serializer.to_yaml(spec)
    assert """
            requestBody:
                content:
                    multipart/form-data:
                        schema:
                            type: object
                            required:
                            - attachments
                            properties:
                                attachments:
                                    type: array
                                    items:
                                        type: string
                                        format: binary
                                        contentMediaType: application/octet-stream
                description: File upload
                required: true
""" in yaml


async def test_optional_from_files_is_not_required(docs: OpenAPIHandler):
    app = get_app()

    @app.router.post("/upload")
    async def upload(attachments: FromFiles | None): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.type == ValueType.OBJECT
    assert schema.required is None
    assert schema.properties["attachments"].type == ValueType.ARRAY
    assert spec.paths["/upload"].post.request_body.required is None


async def test_from_file_is_object_with_binary_property(
    docs: OpenAPIHandler, serializer: Serializer
):
    app = get_app()

    @app.router.post("/upload")
    async def upload(avatar: FromFile): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.type == ValueType.OBJECT
    assert schema.required == ["avatar"]
    assert list(schema.properties.keys()) == ["avatar"]
    _assert_binary_item(schema.properties["avatar"])
    assert spec.paths["/upload"].post.request_body.required is True
    assert not spec.paths["/upload"].post.parameters

    yaml = serializer.to_yaml(spec)
    assert """
            requestBody:
                content:
                    multipart/form-data:
                        schema:
                            type: object
                            required:
                            - avatar
                            properties:
                                avatar:
                                    type: string
                                    format: binary
                                    contentMediaType: application/octet-stream
                description: File upload
                required: true
""" in yaml


async def test_optional_from_file_is_not_required(docs: OpenAPIHandler):
    app = get_app()

    @app.router.post("/upload")
    async def upload(avatar: FromFile | None): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.type == ValueType.OBJECT
    assert schema.required is None
    _assert_binary_item(schema.properties["avatar"])
    assert spec.paths["/upload"].post.request_body.required is None


async def test_from_file_with_json_dto_uses_all_of_with_ref(docs: OpenAPIHandler):
    from blacksheep.server.bindings import FromJSON

    app = get_app()

    @app.router.post("/upload")
    async def upload(meta: FromJSON[UploadMeta], avatar: FromFile): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.all_of is not None
    assert schema.all_of[0] == Reference("#/components/schemas/UploadMeta")
    files_part = schema.all_of[1]
    assert files_part.type == ValueType.OBJECT
    assert files_part.required == ["avatar"]
    _assert_binary_item(files_part.properties["avatar"])
    assert spec.paths["/upload"].post.request_body.required is True


async def test_from_file_and_from_files_are_both_documented(docs: OpenAPIHandler):
    app = get_app()

    @app.router.post("/upload")
    async def upload(avatar: FromFile, attachments: FromFiles): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.type == ValueType.OBJECT
    assert schema.required == ["avatar", "attachments"]
    _assert_binary_item(schema.properties["avatar"])
    assert schema.properties["attachments"].type == ValueType.ARRAY
    _assert_binary_item(schema.properties["attachments"].items)


async def test_from_files_with_json_dto_uses_all_of_with_ref(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    A handler with FromJSON[DTO] and FromFiles is documented as a single
    multipart/form-data body composing the DTO $ref with the file property.
    """
    from blacksheep.server.bindings import FromJSON

    app = get_app()

    @app.router.post("/upload")
    async def upload(meta: FromJSON[UploadMeta], file: FromFiles): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.all_of is not None
    assert len(schema.all_of) == 2
    assert schema.all_of[0] == Reference("#/components/schemas/UploadMeta")
    files_part = schema.all_of[1]
    assert files_part.type == ValueType.OBJECT
    assert files_part.required == ["file"]
    assert files_part.properties["file"].type == ValueType.ARRAY
    _assert_binary_item(files_part.properties["file"].items)
    assert spec.paths["/upload"].post.request_body.required is True
    assert "UploadMeta" in spec.components.schemas

    yaml = serializer.to_yaml(spec)
    assert "application/json:" not in yaml
    assert """
                    multipart/form-data:
                        schema:
                            allOf:
                            -   $ref: '#/components/schemas/UploadMeta'
                            -   type: object
                                required:
                                - file
                                properties:
                                    file:
                                        type: array
                                        items:
                                            type: string
                                            format: binary
                                            contentMediaType: application/octet-stream
""" in yaml


async def test_from_files_with_inline_object_body_merges_properties(
    docs: OpenAPIHandler,
):
    """
    When the body schema is an inline object (e.g. dict), file properties are merged
    into it instead of using allOf.
    """
    from blacksheep.server.bindings import FromJSON

    app = get_app()

    @app.router.post("/upload")
    async def upload(meta: FromJSON[dict], file: FromFiles): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.all_of is None
    assert schema.type == ValueType.OBJECT
    assert schema.additional_properties is not None  # from the dict schema
    assert schema.required == ["file"]
    assert schema.properties["file"].type == ValueType.ARRAY
    _assert_binary_item(schema.properties["file"].items)


async def test_from_form_dto_with_files_drops_urlencoded_content_type(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    FromForm[DTO] alone documents both form content types; combined with FromFiles,
    only multipart/form-data can carry the files.
    """
    app = get_app()

    @app.router.post("/upload")
    async def upload(meta: FromForm[UploadMeta], attachments: FromFiles): ...

    @app.router.post("/no-files")
    async def no_files(meta: FromForm[UploadMeta]): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)

    schema = _get_multipart_schema(spec, "/upload")
    assert schema.all_of[0] == Reference("#/components/schemas/UploadMeta")
    assert schema.all_of[1].properties["attachments"].type == ValueType.ARRAY

    no_files_content = spec.paths["/no-files"].post.request_body.content
    assert set(no_files_content.keys()) == {
        "multipart/form-data",
        "application/x-www-form-urlencoded",
    }


async def test_from_form_dto_with_file_buffer_field(
    docs: OpenAPIHandler, serializer: Serializer
):
    """A FileBuffer field inside a FromForm[DTO] is documented with both markers."""

    @dataclass
    class Profile:
        name: str
        avatar: FileBuffer

    app = get_app()

    @app.router.post("/profile")
    async def create_profile(data: FromForm[Profile]): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)
    profile_schema = spec.components.schemas["Profile"]
    _assert_binary_item(profile_schema.properties["avatar"])

    yaml = serializer.to_yaml(spec)
    assert "multipart/form-data:" in yaml
    assert "contentMediaType: application/octet-stream" in yaml


async def test_file_buffer_body_is_object_with_named_property(
    docs: OpenAPIHandler,
):
    app = get_app()

    @app.router.post("/single")
    async def single(document: FileBuffer): ...

    @app.router.post("/many")
    async def many(documents: list[FileBuffer]): ...

    docs.bind_app(app)
    await app.start()

    spec = docs.generate_documentation(app)

    single_schema = _get_multipart_schema(spec, "/single")
    assert single_schema.type == ValueType.OBJECT
    assert single_schema.required == ["document"]
    _assert_binary_item(single_schema.properties["document"])

    many_schema = _get_multipart_schema(spec, "/many")
    assert many_schema.type == ValueType.OBJECT
    assert many_schema.required == ["documents"]
    assert many_schema.properties["documents"].type == ValueType.ARRAY
    _assert_binary_item(many_schema.properties["documents"].items)


async def test_custom_binder_with_body_docs(
    docs: OpenAPIHandler, serializer: Serializer
):
    """
    A custom binder configured with BinderBodyDocs contributes properties to the
    multipart/form-data request body and never produces components/parameters.
    """
    from blacksheep.messages import Request
    from blacksheep.server.bindings import Binder, BoundValue
    from blacksheep.server.openapi.v3 import BinderBodyDocs, get_binary_schema

    class FromSingleFile(BoundValue[FileBuffer]):
        pass

    class SingleFileBinder(Binder):
        handle = FromSingleFile

        async def get_value(self, request: Request):
            files = await request.files()
            return FileBuffer.from_form_part(files[0])

    app = get_app()

    @app.router.post("/upload")
    async def upload(file: FromSingleFile): ...

    docs.bind_app(app)
    docs.set_binder_docs(
        SingleFileBinder,
        BinderBodyDocs(properties={"file": get_binary_schema()}, required=["file"]),
    )
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.type == ValueType.OBJECT
    assert schema.required == ["file"]
    _assert_binary_item(schema.properties["file"])
    assert spec.paths["/upload"].post.request_body.required is True
    assert not spec.paths["/upload"].post.parameters
    assert spec.components.parameters is None

    yaml = serializer.to_yaml(spec)
    assert "components/parameters" not in yaml
    assert "parameters: []" in yaml


async def test_custom_binder_body_docs_with_dto_body(docs: OpenAPIHandler):
    """Custom binder body docs are composed with a DTO body using allOf."""
    from blacksheep.messages import Request
    from blacksheep.server.bindings import Binder, BoundValue, FromJSON

    class FromSingleFile(BoundValue[FileBuffer]):
        pass

    class SingleFileBinder(Binder):
        handle = FromSingleFile

        async def get_value(self, request: Request):
            files = await request.files()
            return FileBuffer.from_form_part(files[0])

    app = get_app()

    @app.router.post("/upload")
    async def upload(meta: FromJSON[UploadMeta], file: FromSingleFile): ...

    docs.bind_app(app)
    docs.set_binder_body_docs(
        SingleFileBinder, properties={"file": docs.get_schema_by_type(FileBuffer)}
    )
    await app.start()

    spec = docs.generate_documentation(app)
    schema = _get_multipart_schema(spec, "/upload")

    assert schema.all_of[0] == Reference("#/components/schemas/UploadMeta")
    files_part = schema.all_of[1]
    assert files_part.required is None
    _assert_binary_item(files_part.properties["file"])
    assert spec.components.parameters is None


async def test_binary_parameter_docs_warn_and_fall_back_to_string(
    docs: OpenAPIHandler,
):
    """A binary schema is never emitted for a query/header/path/cookie parameter."""
    from blacksheep.server.bindings import FromQuery

    app = get_app()

    @app.router.get("/search")
    async def search(token: FromQuery[bytes]): ...

    docs.bind_app(app)

    with pytest.warns(UserWarning, match="binary schema"):
        # docs are generated at application start, and again here
        await app.start()
        spec = docs.generate_documentation(app)

    (parameter,) = spec.paths["/search"].get.parameters
    assert parameter.in_ == ParameterLocation.QUERY
    assert parameter.schema.type == ValueType.STRING
    assert parameter.schema.format is None
    assert parameter.schema.content_media_type is None


def test_set_binder_docs_warns_for_binary_parameter(docs: OpenAPIHandler):
    from openapidocs.v3 import Parameter

    from blacksheep.server.bindings import Binder

    class SomeBinder(Binder):
        async def get_value(self, request):  # pragma: no cover
            return None

    with pytest.warns(UserWarning, match="can never carry a file"):
        docs.set_binder_docs(
            SomeBinder,
            [
                Parameter(
                    "file",
                    ParameterLocation.QUERY,
                    schema=Schema(type=ValueType.STRING, format=ValueFormat.BINARY),
                )
            ],
        )


# endregion
