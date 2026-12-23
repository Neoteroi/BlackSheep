import time
from typing import Any

import pytest
from essentials.secrets import Secret
from guardpost import Identity

from blacksheep.messages import Request, Response
from blacksheep.server.authentication.cookie import CookieAuthentication
from blacksheep.server.dataprotection import generate_secret
from blacksheep.utils import ensure_str
from blacksheep.utils.time import utcnow


def get_auth_cookie(handler: CookieAuthentication, data: Any) -> str:
    response = Response(200)
    handler.set_cookie(data, response)
    return handler.cookie_name + "=" + response.cookies[handler.cookie_name].value


async def test_cookie_authentication():
    handler = CookieAuthentication()

    request = Request("GET", b"/", headers=[])

    await handler.authenticate(request)

    assert request.user is not None
    assert request.user.is_authenticated() is False

    request = Request(
        "GET",
        b"/",
        headers=[
            (
                b"cookie",
                get_auth_cookie(
                    handler, {"id": 1, "email": "example@neoteroi.dev"}
                ).encode(),
            )
        ],
    )

    await handler.authenticate(request)

    assert isinstance(request.user, Identity)
    assert request.user.is_authenticated() is True
    assert request.user.authentication_mode == handler.auth_scheme
    assert request.user.claims.get("email") == "example@neoteroi.dev"


async def test_cookie_authentication_handles_invalid_signature():
    handler = CookieAuthentication()

    request = Request(
        "GET",
        b"/",
        headers=[
            (
                b"cookie",
                get_auth_cookie(
                    handler, {"id": 1, "email": "example@neoteroi.dev"}
                ).encode(),
            )
        ],
    )

    other_handler = CookieAuthentication(
        secret_keys=[Secret.from_plain_text(generate_secret())]
    )
    await other_handler.authenticate(request)

    assert request.user is not None
    assert request.user.is_authenticated() is False


@pytest.mark.parametrize(
    "exp,authenticated",
    [
        (time.time() + 600, True),
        (time.time() - 1, False),
        (1000000000, False),
        ("9999999999", False),
    ],
)
async def test_cookie_authentication_validates_exp(exp, authenticated):
    handler = CookieAuthentication()
    value = ensure_str(handler.serializer.dumps({"id": 1, "exp": exp}))
    cookie = f"{handler.cookie_name}={value}"
    request = Request("GET", b"/", headers=[(b"cookie", cookie.encode())])

    await handler.authenticate(request)

    assert request.user is not None
    assert request.user.is_authenticated() is authenticated


def test_cookie_authentication_unset_cookie():
    handler = CookieAuthentication()

    response = Response(200)
    handler.unset_cookie(response)

    cookie_header = response.cookies[handler.cookie_name]
    assert cookie_header is not None
    assert cookie_header.expires is not None
    assert cookie_header.expires < utcnow()
