from datetime import datetime

import pytest

from blacksheep import (
    Cookie,
    CookieSameSiteMode,
    datetime_from_cookie_format,
    datetime_to_cookie_format,
    parse_cookie,
    scribe,
)
from blacksheep.cookies import CookieValueExceedsMaximumLength

COOKIES = [
    (
        "Foo",
        "Power",
        None,
        None,
        None,
        False,
        False,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo=Power",
    ),
    (
        "Foo",
        "Hello World;",
        None,
        None,
        None,
        False,
        False,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo=Hello%20World%3B",
    ),
    (
        "Foo; foo",
        "Hello World;",
        None,
        None,
        None,
        False,
        False,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo%3B%20foo=Hello%20World%3B",
    ),
    (
        "Foo",
        "Power",
        datetime(2018, 8, 17, 20, 55, 4),
        None,
        None,
        False,
        False,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo=Power; Expires=Fri, 17 Aug 2018 20:55:04 GMT",
    ),
    (
        "Foo",
        "Power",
        datetime(2018, 8, 17, 20, 55, 4),
        "something.org",
        None,
        False,
        False,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo=Power; Expires=Fri, 17 Aug 2018 20:55:04 GMT; Domain=something.org",
    ),
    (
        "Foo",
        "Power",
        datetime(2018, 8, 17, 20, 55, 4),
        "something.org",
        "/",
        True,
        False,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo=Power; Expires=Fri, 17 Aug 2018 20:55:04 GMT; Domain=something.org; Path=/; HttpOnly",
    ),
    (
        "Foo",
        "Power",
        datetime(2018, 8, 17, 20, 55, 4),
        "something.org",
        "/",
        True,
        True,
        -1,
        CookieSameSiteMode.UNDEFINED,
        b"Foo=Power; Expires=Fri, 17 Aug 2018 20:55:04 GMT; Domain=something.org; Path=/; HttpOnly; Secure",
    ),
    (
        "Foo",
        "Power",
        datetime(2018, 8, 17, 20, 55, 4),
        "something.org",
        "/",
        True,
        True,
        -1,
        CookieSameSiteMode.LAX,
        b"Foo=Power; Expires=Fri, 17 Aug 2018 20:55:04 GMT; Domain=something.org; Path=/; HttpOnly; Secure; SameSite=Lax",
    ),
    (
        "Foo",
        "Power",
        datetime(2018, 8, 17, 20, 55, 4),
        "something.org",
        "/",
        True,
        True,
        200,
        CookieSameSiteMode.STRICT,
        b"Foo=Power; Expires=Fri, 17 Aug 2018 20:55:04 GMT; Max-Age=200; "
        b"Domain=something.org; Path=/; HttpOnly; Secure; SameSite=Strict",
    ),
]


@pytest.mark.parametrize(
    "name,value,expires,domain,path,http_only,secure,max_age,same_site,expected_result",
    COOKIES,
)
def test_write_cookie(
    name,
    value,
    expires,
    domain,
    path,
    http_only,
    secure,
    max_age,
    same_site,
    expected_result,
):
    cookie = Cookie(
        name,
        value,
        expires,
        domain,
        path,
        http_only,
        secure,
        max_age,
        same_site,
    )
    value = scribe.write_response_cookie(cookie)
    assert value == expected_result


@pytest.mark.parametrize(
    "name,value,expires,domain,path,http_only,secure,max_age,same_site,expected_result",
    COOKIES,
)
def test_parse_cookie(
    name,
    value,
    expires,
    domain,
    path,
    http_only,
    secure,
    max_age,
    same_site,
    expected_result,
):
    cookie = parse_cookie(expected_result)
    assert cookie is not None
    assert cookie.name == name
    assert cookie.value == value
    if expires:
        assert cookie.expires is not None
        assert cookie.expires == expires
    assert cookie.domain == domain
    assert cookie.path == path
    assert cookie.http_only == http_only
    assert cookie.secure == secure
    if max_age is not None:
        assert cookie.max_age == max_age


@pytest.mark.parametrize(
    "value,expected_result",
    [
        [b"Sun, 27-Jan-2019 20:40:54 GMT", datetime(2019, 1, 27, 20, 40, 54)],
        [b"Sun, 27 Jan 2019 20:40:54 GMT", datetime(2019, 1, 27, 20, 40, 54)],
        [b"Wed, 21 Oct 2015 07:28:00 GMT", datetime(2015, 10, 21, 7, 28, 00)],
        [b"Thu, 31-Dec-37 23:55:55 GMT", datetime(2037, 12, 31, 23, 55, 55)],
        [b"Tuesday, 08-Feb-94 14:15:29 GMT", datetime(1994, 2, 8, 14, 15, 29)],
        [b"09 Feb 1994 22:23:32 GMT", datetime(1994, 2, 9, 22, 23, 32)],
        [b"08-Feb-94 14:15:29 GMT", datetime(1994, 2, 8, 14, 15, 29)],
        [b"08-Feb-1994 14:15:29 GMT", datetime(1994, 2, 8, 14, 15, 29)],
    ],
)
def test_datetime_from_cookie_format(value, expected_result):
    parsed = datetime_from_cookie_format(value)
    assert parsed == expected_result


@pytest.mark.parametrize(
    "expected_result,value",
    [
        [b"Sun, 27 Jan 2019 20:40:54 GMT", datetime(2019, 1, 27, 20, 40, 54)],
        [b"Wed, 21 Oct 2015 07:28:00 GMT", datetime(2015, 10, 21, 7, 28, 00)],
    ],
)
def test_datetime_to_cookie_format(expected_result, value):
    bytes_value = datetime_to_cookie_format(value)
    assert bytes_value == expected_result


@pytest.mark.parametrize(
    "value,expected_name,expected_value,expected_path",
    [
        (
            b"ARRAffinity=c12038089a7sdlkj1237192873; Path=/; HttpOnly; Domain=example.scm.azurewebsites.net",
            "ARRAffinity",
            "c12038089a7sdlkj1237192873",
            "/",
        ),
        (
            b"ARRAffinity=c12038089a7sdlkj1237192873;Path=/;HttpOnly;Domain=example.scm.azurewebsites.net",
            "ARRAffinity",
            "c12038089a7sdlkj1237192873",
            "/",
        ),
        (
            b"1P_JAR=2020-08-23-11; expires=Tue, 22-Sep-2020 11:13:40 GMT; path=/; domain=.google.com; Secure",
            "1P_JAR",
            "2020-08-23-11",
            "/",
        ),
        (
            b"NID=204=0K7PurlER1icDcU_vBBCFWff0gPjtSX3saNz-AXBmkjWGi7RWl_XEeV4uAUuHdX0qsAJbaAhl8E-fZTjwMlTyB9Du_bkal2PHdlnz6h0iKsBNjC5ee8JePM-0PW6hCKdyxyORH6Dzhd7kkvJBhZzk6HQz0QeP8vi9h9eDGL0RGs; expires=Mon, 22-Feb-2021 11:13:40 GMT; path=/; domain=.google.com; HttpOnly",
            "NID",
            "204=0K7PurlER1icDcU_vBBCFWff0gPjtSX3saNz-AXBmkjWGi7RWl_XEeV4uAUuHdX0qsAJbaAhl8E-fZTjwMlTyB9Du_bkal2PHdlnz6h0iKsBNjC5ee8JePM-0PW6hCKdyxyORH6Dzhd7kkvJBhZzk6HQz0QeP8vi9h9eDGL0RGs",
            "/",
        ),
        (
            b"session=gAAAAABgVeIWAXQ5iCbIgXThcx9IFORha534yIqw2ZjnqiTKIw7xBcnk-Tc8pvuTpLEuFSv3NRJkr83WBdhc0dpjZrEGBUNCFV8YK17hka43KanCxW5FMhrP00AxvGYyKZ2-vy4CEUIcsN92JAvV763u_ZCZzSpraw==",
            "session",
            "gAAAAABgVeIWAXQ5iCbIgXThcx9IFORha534yIqw2ZjnqiTKIw7xBcnk-Tc8pvuTpLEuFSv3NRJkr83WBdhc0dpjZrEGBUNCFV8YK17hka43KanCxW5FMhrP00AxvGYyKZ2-vy4CEUIcsN92JAvV763u_ZCZzSpraw==",
            None,
        ),
    ],
)
def test_parse_cookie_separators(value, expected_name, expected_value, expected_path):
    cookie = parse_cookie(value)

    assert cookie is not None
    assert cookie.name == expected_name
    assert cookie.value == expected_value
    assert cookie.path == expected_path


def test_raise_for_value_exceeding_length():
    with pytest.raises(CookieValueExceedsMaximumLength):
        Cookie("crash", "A" * 4967)

    with pytest.raises(CookieValueExceedsMaximumLength):
        Cookie("crash", "A" * 5000)


@pytest.mark.parametrize(
    "name,value,expected_repr",
    [
        ("session", "abc123xyz", "<Cookie session: abc...>"),
        ("token", "verylongvalue", "<Cookie token: ver...>"),
        ("id", "12345", "<Cookie id: 123...>"),
        ("short", "ab", "<Cookie short: ab...>"),
        ("tiny", "x", "<Cookie tiny: x...>"),
        ("empty", "", "<Cookie empty: ...>"),
        ("exact", "123", "<Cookie exact: 123...>"),
        ("special", "a!@#$%^&*()", "<Cookie special: a!@...>"),
    ],
)
def test_cookie_repr(name, value, expected_repr):
    cookie = Cookie(name, value)
    assert repr(cookie) == expected_repr


def test_cookie_equality_with_string():
    cookie = Cookie("session", "abc123")
    assert cookie == "abc123"
    assert not (cookie == "different")


def test_cookie_equality_with_bytes():
    cookie = Cookie("session", "abc123")
    assert cookie == b"abc123"
    assert not (cookie == b"different")


def test_cookie_equality_with_cookie():
    cookie1 = Cookie("session", "abc123")
    cookie2 = Cookie("session", "abc123")
    cookie3 = Cookie("session", "different")
    cookie4 = Cookie("different", "abc123")

    assert cookie1 == cookie2
    assert not (cookie1 == cookie3)
    assert not (cookie1 == cookie4)


def test_cookie_equality_with_other_types():
    cookie = Cookie("session", "abc123")
    assert cookie.__eq__(123) == NotImplemented
    assert cookie.__eq__(None) == NotImplemented
    assert cookie.__eq__([]) == NotImplemented


def test_cookie_clone():
    original = Cookie(
        "session",
        "abc123",
        expires=datetime(2025, 12, 31, 23, 59, 59),
        domain="example.com",
        path="/app",
        http_only=True,
        secure=True,
        max_age=3600,
        same_site=CookieSameSiteMode.STRICT,
    )

    cloned = original.clone()

    assert cloned is not original
    assert cloned.name == original.name
    assert cloned.value == original.value
    assert cloned.expires == original.expires
    assert cloned.domain == original.domain
    assert cloned.path == original.path
    assert cloned.http_only == original.http_only
    assert cloned.secure == original.secure
    assert cloned.max_age == original.max_age
    assert cloned.same_site == original.same_site


def test_cookie_clone_independence():
    original = Cookie("session", "original")
    cloned = original.clone()

    cloned.value = "modified"

    assert original.value == "original"
    assert cloned.value == "modified"


def test_cookie_empty_name_raises_error():
    with pytest.raises(ValueError, match="A cookie name is required"):
        Cookie("", "value")


def test_cookie_name_setter_validation():
    cookie = Cookie("valid", "value")

    with pytest.raises(ValueError, match="A cookie name is required"):
        cookie.name = ""


def test_cookie_value_setter():
    cookie = Cookie("session", "initial")
    assert cookie.value == "initial"

    cookie.value = "updated"
    assert cookie.value == "updated"


def test_cookie_value_setter_exceeds_length():
    cookie = Cookie("session", "short")

    with pytest.raises(CookieValueExceedsMaximumLength):
        cookie.value = "A" * 5000


def test_cookie_value_with_multibyte_characters():
    # Test that byte length is checked, not character length
    # Each emoji is typically 4 bytes
    value = "🍪" * 1025  # Should exceed 4096 bytes

    with pytest.raises(CookieValueExceedsMaximumLength):
        Cookie("emoji", value)


def test_cookie_value_multibyte_within_limit():
    # 1000 characters of 2-byte chars = 2000 bytes, within limit
    value = "ñ" * 1000
    cookie = Cookie("multibyte", value)
    assert cookie.value == value


def test_parse_cookie_large_max_age():
    # Regression test: max-age > 2^31 must not raise OverflowError (issue #675).
    large_max_age = 2**32 + 1  # exceeds C int range
    raw = f"session=abc; Max-Age={large_max_age}".encode()
    cookie = parse_cookie(raw)
    assert cookie.max_age == large_max_age


@pytest.mark.parametrize(
    "value",
    [
        b"session=abc; Path=/app;Secure;HttpOnly;Max-Age=60;SameSite=Lax",
        b"session=abc;Path=/app; Secure; HttpOnly; Max-Age=60; SameSite=Lax",
        b"session=abc;Path=/app;Secure; HttpOnly;Max-Age=60; SameSite=Lax",
    ],
)
def test_parse_cookie_mixed_separators(value):
    cookie = parse_cookie(value)

    assert cookie.name == "session"
    assert cookie.value == "abc"
    assert cookie.path == "/app"
    assert cookie.secure is True
    assert cookie.http_only is True
    assert cookie.max_age == 60
    assert cookie.same_site == CookieSameSiteMode.LAX


def test_parse_cookie_named_like_an_attribute():
    cookie = parse_cookie(b"path=/app; Secure")

    assert cookie.name == "path"
    assert cookie.value == "/app"
    assert cookie.path is None
    assert cookie.secure is True
