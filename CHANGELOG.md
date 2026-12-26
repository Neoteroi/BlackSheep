# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

- Add support for OpenAPI 3.2. The generated version is still `3.1.0` by default, use
  `OpenAPIHandler(..., openapi_version="3.2.0")` to opt in.
- Document request handlers returning `AsyncIterable[ServerSentEvent]` with content
  type `text/event-stream` instead of `application/json`. `ServerSentEvent` can be
  used as a generic type, like in `AsyncIterable[ServerSentEvent[Foo]]`, to describe
  the type of the events data using `itemSchema` in OpenAPI 3.2.
- Add `item_type` and `events` to `ContentInfo`, to document the items of a streamed
  response and server-sent events by event name.
- Add `router.query` and `router.add_query` for the HTTP `QUERY` method. In OpenAPI
  3.2, `QUERY` and custom HTTP methods are included in the documentation.
- Use `null` types instead of `nullable` in OpenAPI 3.2, since `nullable` was removed
  from the specification.
- Upgrade the default version of Scalar UI to `1.89.0`.
- Fix the blank page in the default ReDoc UI, by loading ReDoc 3 as an ES module.

## [2.7.0] - 2026-12-23 :christmas_tree:

- Improve header ergonomics: dictionary-style assignment and `Headers.update()`
  accept strings or bytes, so `response.headers["X-Example"] = "value"` is
  supported while headers remain stored internally as bytes. String names use
  ASCII and string values use Latin-1; unrepresentable characters raise
  `UnicodeEncodeError`. Assignment still replaces all case-insensitive matches.
- Add `Headers.get_text_values(name, encoding="latin-1")` to decode matching
  values on demand as a tuple, preserving repeated header entries.
  `get_first_text()` returns the first value as a string, or `None` when absent;
  `get_single_text()` returns a string and requires exactly one matching entry,
  raising `ValueError` otherwise. Both also accept an explicit encoding.
  Existing byte-valued reads and low-level byte-based methods remain unchanged.
- Complete header dictionary symmetry: lookup, membership, and deletion accept
  string or byte names; lookup always returns byte values. Add `Headers.add_text()`
  to append without replacing matches, and `Headers.from_values()` to build a
  byte-backed collection from mappings or iterables while preserving duplicates.
- Use the same ASCII-name/Latin-1-value policy for HTTP client `headers=` and
  `default_headers=`, route header filters, and testing-client iterable headers.
  Previously, HTTP client string values required ASCII. Testing-client dictionaries
  retain their historical UTF-8 encoding for backward compatibility.
  Pass explicitly encoded bytes for field-specific encodings.
- Preserve raw header values when sending HTTP/2 requests, without decoding them
  as UTF-8, so Latin-1 values and explicitly encoded bytes reach the wire unchanged.
- Improve the security of the OpenID Connect integration. Upgrading is
  recommended for all applications using `use_openid_connect`.
  - Sign-in flow data is now stored in a short-lived, per-flow, signed `HttpOnly`
    cookie, and the OAuth `state` parameter is an opaque value. The callback
    responds with `400 Invalid state` when the `state` parameter or its cookie is
    missing, invalid, or expired.
  - New `OpenIDSettings.state_max_age` (default `900` seconds), to control how
    long a user can take to complete a sign-in flow.
  - `ParametersBuilder.build_signin_parameters` and
    `OpenIDConnectHandler.get_redirect_uri` accept an optional `state` dictionary,
    updated in place with the data the caller must persist.
    `OpenIDConnectHandler` adds `set_state_cookie`, `unset_state_cookie`, and
    `restore_state`. Custom code that called `build_signin_parameters` directly to
    redirect users must now persist the state, or use `redirect_to_sign_in`.
  - Sign-in flows in progress during the upgrade fail once. With `form_post`, the
    state cookie is always `Secure`: serve the application over HTTPS (browsers
    accept `Secure` cookies on `http://localhost`, except Safari).
  - Improve the validation of the path used to redirect users after sign-in.
  - Improve the output of the HTML page returned by `JWTOpenIDTokensHandler`.
- `CookieAuthentication` now rejects cookies whose `exp` claim is in the past,
  or is not a number.
- Add `blacksheep.server.dataprotection.get_timed_serializer`.

## [2.6.4] - 2026-10-11 :libra:

- Add a `vary` parameter to the `cache_control` decorator and to
  `CacheControlMiddleware`, to add field names to the `Vary` response header
  (e.g. `@cache_control(max_age=60, vary=["Accept-Language"])`). Names already
  listed in the response `Vary` header are not repeated (case-insensitive), and
  nothing is added when the response has `Vary: *`.
- Fix `GzipMiddleware` to add `Vary: Accept-Encoding` to responses that are
  eligible for compression (also when not compressed for a given request), so
  that shared caches and CDNs do not serve a compressed response to clients that
  don't support it, or vice versa.
- Fix [#688](https://github.com/Neoteroi/BlackSheep/issues/688): `import_child_modules`
  derived the dotted import path for auto-imported routes/controllers from
  `os.path.relpath`, which resolves relative to the process's current working
  directory. When an app is installed as a package (e.g. via `uv tool install`)
  and started from an unrelated working directory, this produced a bogus dotted
  path and raised `ModuleNotFoundError` instead of importing the routes. The
  dotted path is now built from the folder's own location, walking up its
  parent directories while they contain `__init__.py`, so it reflects the
  actual package structure and no longer depends on the cwd. By @pctablet505.
- Fix CORS middleware never emitting a wildcard `Access-Control-Allow-Origin`
  alongside `Access-Control-Allow-Credentials: true`. Per the Fetch spec this
  combination is invalid and browsers reject the response outright, so
  credentialed requests against a wildcard-origin, credentials-enabled policy
  would fail in the browser even though the server responded `200`. The
  specific request `Origin` is now echoed back instead of `*` whenever
  credentials are allowed, matching the existing behaviour for non-wildcard
  origins. By @sridhar-3009.
- Fix `ForwardedHeadersMiddleware.should_validate_client_ip()` (used by
  `accept_only_proxied_requests`) so that setting
  `accept_only_proxied_requests=False` is honored even when `known_networks`
  is also configured. Due to Python operator precedence (`and` binds tighter
  than `or`), the previous condition always validated the client IP whenever
  `known_networks` was non-empty, regardless of
  `accept_only_proxied_requests`,   contradicting the documented behaviour. By @sridhar-3009.
- Clarify docstrings of `CookieAuthentication.set_cookie`, `CookiesTokensStore`,
  and the OIDC cookie result-handlers: the `id_token`/`access_token`/
  `refresh_token` cookies are only **signed** (tamper-proof) via
  `itsdangerous.URLSafeSerializer`, not encrypted, so their contents remain
  readable to anyone with access to the cookie. By @sridhar-3009.
- Fix OpenAPI generation for Pydantic discriminated unions: `discriminator.mapping`
  values were left pointing at `#/$defs/Name` (JSON Schema) instead of
  `#/components/schemas/Name` (OpenAPI), because the reference rewriter only handled
  `$ref` keys and mapping values are plain strings. Pydantic is now asked for
  OpenAPI-shaped references via `ref_template`, and the rewriter also normalizes
  plain string pointers (including inside lists), so hand-written `#/$defs/...`
  pointers in `json_schema_extra` are covered too. Applies to both `BaseModel`
  subclasses and Pydantic dataclasses. By @martinmkhitaryan.
- Add `FromFile` to bind a single named multipart file as `FormPart`. Unlike
  `FromFiles` (every uploaded file as `list[FormPart]`), `FromFile` reads only
  the parts matching the parameter name and expects exactly one. A missing
  required file raises `MissingParameterError`; `FromFile | None` is optional.
  Several `FromFile` parameters, or `FromFile` next to `FromFiles` / a body
  binder, are supported. OpenAPI documents it as a named `format: binary`
  property (not an array). By @martinmkhitaryan.

- Fix OpenAPI documentation of file uploads, so that Swagger UI renders an
  **Upload** control for every file field, whatever its name, with or without a
  DTO body on the same handler:
  - `FromFiles` is now documented as a `multipart/form-data` **object** schema with
    one `type: array` property named after the handler parameter (the specification
    requires an object with named parts; the previous top-level array produced no
    upload button). `required` is derived from the binder: `FromFiles | None` is
    documented as optional.
  - Handlers combining a body binder (`FromJSON[T]`, `FromForm[T]`, …) with
    `FromFiles` no longer silently drop the files: a single `multipart/form-data`
    media type is emitted, composing the DTO `$ref` with the file properties using
    `allOf` (inline object schemas are merged instead). Other content types, which
    cannot carry files, are dropped for these operations.
  - `FileBuffer` and `bytes` are documented with both the OpenAPI 3.0 marker
    (`format: binary`) and the OpenAPI 3.1 / JSON Schema 2020-12 marker
    (`contentMediaType: application/octet-stream`).
  - `FileBuffer` / `list[FileBuffer]` used directly as request body are documented
    as an object with a property named after the parameter.

  By @martinmkhitaryan.
- Add `BinderBodyDocs` and `OpenAPIHandler.set_binder_body_docs()`, so custom binders
  can be documented as named parts of the `multipart/form-data` request body instead
  of parameters (`set_binder_docs()` also accepts a `BinderBodyDocs`). A Parameter
  Object can only be in `path`, `query`, `header` or `cookie`, so this is the only
  valid way to document a custom file binder; such docs are never moved to
  `components/parameters`. By @martinmkhitaryan.
- Never emit a binary schema for a `query`, `path`, `header` or `cookie` parameter:
  a `UserWarning` is issued and the parameter is documented as a plain string.
  `set_binder_docs()` also warns when given a `Parameter` with a binary schema.
  By @martinmkhitaryan.
- Add `get_binary_schema()` and `is_binary_schema()` helpers in
  `blacksheep.server.openapi.v3`. By @martinmkhitaryan.

## [2.6.3] - 2026-06-04 :croissant:

- Fix [#673](https://github.com/Neoteroi/BlackSheep/issues/673): `JWTOpenIDTokensHandler.authenticate`
  was discarding the `Identity` returned by the inner `auth_handler`, causing
  `request.identity` to always be empty. Also fixes the refresh token not being
  attached to the identity when a refresh token header is present.
- Fix [#675](https://github.com/Neoteroi/BlackSheep/issues/675): fix `OverflowError`
  when serving large files inefficiently; `get_chunks` in `scribe.pyx` used a C `int`
  loop variable that overflows for responses larger than ~2 GB. Changed to `Py_ssize_t`.
- Fix potential `OverflowError` in `cookies.pyx`: `Cookie.max_age` and the local
  variable in `parse_cookie` were declared as C `int`; changed to `long long`.
- Fix [#674](https://github.com/Neoteroi/BlackSheep/issues/674): OpenAPI generator
  crashed with `AttributeError` when a handler returned `AsyncIterable[ServerSentEvent]`
  (or any `collections.abc` async-iterable generic). `_try_get_schema_for_generic` now
  skips types whose origin has no `__parameters__`.
- Feature [#679](https://github.com/Neoteroi/BlackSheep/issues/679): add `on_response`
  async callback to `serve_files()` and `serve_files_dynamic()`. The callback receives
  `(request, response)` and can mutate the response in-place (e.g. inject a dynamic
  `Content-Security-Policy` header). It is called for every response produced by the
  static file handler.
- Fix [#643](https://github.com/Neoteroi/BlackSheep/issues/643): `use_authorization()`
  no longer overrides exception handlers that the user has already registered for
  `UnauthorizedError`, `ForbiddenError`, `AuthenticateChallenge`, or
  `RateLimitExceededError`. Framework defaults are now installed via `setdefault`
  so user-defined handlers win regardless of registration order.

## [2.6.2] - 2026-02-25 :gift:

- Fix regression that broke compatibility with `Starlette` mounts
  [#668](https://github.com/Neoteroi/BlackSheep/issues/668).
  Add integration tests to verify support for `Starlette` and `Piccolo-Admin`.
  Reported by @snow-born and @sinisaos.
- Fix [#561](https://github.com/Neoteroi/BlackSheep/issues/561): fix support for `PYTHONOPTIMIZE=2`.
- Add support for baking OpenAPI Specification files to disk, to support running
  with `PYTHONOPTIMIZE=2` (or `-OO`) where docstrings are stripped and cannot be
  used to enrich OpenAPI Documentation automatically.
  - Add `save_spec(destination)` method to `OpenAPIHandler`: writes both the JSON
    and YAML variants of the current in-memory spec to disk.
  - Add `spec_file` parameter to `OpenAPIHandler`: when set, `build_docs` loads the
    pre-baked spec from disk instead of regenerating it. If the files do not exist
    yet on startup they are generated and saved automatically (first-startup
    auto-bake), then loaded from disk on every subsequent startup.
  - Add `APP_SPEC_FILE` environment variable as a zero-code-change alternative to
    `spec_file=`: set it in TEST / PROD environments to activate the baked-spec
    path without any application code change.
  - Issue a `UserWarning` when `PYTHONOPTIMIZE >= 2` and a request handler has no
    docstring, advising the user to bake the spec file.

  **Proposed workflow:**

  ```python
  # 1. bake_spec.py — run once in CI, without -OO
  import asyncio
  from myapp import app, docs

  asyncio.run(app.start())
  docs.save_spec("./openapi.json")  # also writes ./openapi.yaml
  ```

  ```bash
  # 2. ship the files with the application, then in TEST / PROD:
  export APP_SPEC_FILE=./openapi.json
  ```

  No application code change is required between environments.
- Add support for **PKCE** (Proof Key for Code Exchange, [RFC 7636](https://datatracker.ietf.org/doc/html/rfc7636)) to the OpenID Connect implementation.
  - New `use_pkce: bool` setting on `OpenIDSettings`. When enabled, a `code_verifier`
    is generated per sign-in request, stored inside the signed `state` parameter, and
    the corresponding `code_challenge` (S256) is sent to the authorization endpoint.
    The verifier is passed automatically in the token exchange request.
  - New `response_mode: str | None` setting on `OpenIDSettings`, with automatic
    detection via `get_response_mode()`:
    - PKCE **with** `client_secret` (confidential client, recommended for web apps) →
      `"form_post"` — the authorization code arrives via `POST` form data. This is the
      same behaviour as the existing secret-only flow, with PKCE added as an extra layer
      of protection, consistent with [OAuth 2.1](https://datatracker.ietf.org/doc/html/draft-ietf-oauth-v2-1-12)
      best practices.
    - PKCE **without** `client_secret` (public client, e.g. native/desktop apps) →
      `"query"` — the authorization code arrives via a `GET` redirect with the code in
      the query string (this scenario is not supported by some identity providers).
    - The value can be overridden explicitly if a specific provider requires it.
  - The callback route is registered as `GET` or `POST` automatically based on the
    effective `response_mode`.
  - New module-level helpers: `generate_pkce_code_verifier()` and
    `generate_pkce_code_challenge()`, both exported from
    `blacksheep.server.authentication.oidc`.

  **PKCE + secret (extra layer of security for server-side web apps):**

  ```python
  use_openid_connect(
      app,
      OpenIDSettings(
          client_id="...",
          client_secret=Secret("..."),  # confidential client
          authority="https://<AUTHORITY>",
          use_pkce=True,                # adds code_challenge on top of the secret
      ),
  )
  ```

- Fix [#514](https://github.com/Neoteroi/BlackSheep/issues/514) — add support for
  **multiple request body formats** on a single endpoint.
  - New `MultiFormatBodyBinder`: holds an ordered list of inner `BodyBinder`s and
    dispatches `get_value` to the first whose `matches_content_type` returns `True`.
    Returns HTTP **415 Unsupported Media Type** when the binder is required and no
    inner binder matches the request's `Content-Type`.
  - **Union annotation syntax** — the normalization layer detects a union of
    body-binder `BoundValue` types and automatically builds a
    `MultiFormatBodyBinder`:

    ```python
    async def create_item(data: FromJSON[Item] | FromForm[Item]) -> Item: ...
    # optional variant
    async def create_item(data: FromJSON[Item] | FromForm[Item] | None) -> Item: ...
    ```

  - New **`FromBody[T]`** convenience type: equivalent to
    `FromJSON[T] | FromForm[T]`, useful when you want to accept both structured
    formats without being explicit:

    ```python
    async def create_item(data: FromBody[Item]) -> Item: ...
    ```

  - Add new **`FromXML[T]`** and **`XMLBinder`**: parse `application/xml` / `text/xml`
    request bodies using [`defusedxml`](https://github.com/tiran/defusedxml),
    protecting against **XXE injection**, **entity expansion (billion laughs)**,
    and **DTD-based attacks**. Security exceptions propagate unmodified so the
    application can distinguish attack attempts from ordinary malformed input.
    Install the extra with `pip install blacksheep[xml]`.
  - All new types compose freely:

    ```python
    async def create_item(data: FromJSON[Item] | FromXML[Item] | FromForm[Item]): ...
    ```

  - **OpenAPI Specification** is generated correctly for all combinations: each
    accepted content type appears as a separate entry under `requestBody.content`,
    all referencing the same schema.

## [2.6.1] - 2026-02-22 :cat:

- Fix missing escaping in `multipart/form-data` filenames and content-disposition headers.
- Fix [#193](https://github.com/Neoteroi/BlackSheep/issues/193), adding support for [`a2wsgi`](https://github.com/abersheeran/a2wsgi).
- `raw_path` is optional in ASGI specification. If not present, now the `instantiate_request` method automatically obtains it from `path` and sets it in the scope.
- Static files are now served with `Content-Length` header instead of `Transfer-Encoding: chunked` when file size is known. This improves compatibility with `WSGI` servers via `a2wsgi`.
- Automatically run the `Application` start logic if the `__call__` method is called with **http** or **websocket** messages. This is useful when `lifespan` events are not supported, like when using `WSGI`.
- Fix the issue [#396](https://github.com/Neoteroi/BlackSheep/issues/396). Requests for mounted apps are redirected to a directory (ending with '/') only if the request includes a `Sec-Fetch-Mode: navigate`, which is used by modern browsers to inform the server the request is for navigation. This way, mounted apps serving HTML documents containing relative links work properly (their path must end with `/`). Reported by @satori1995.
- Fix the issue [#256](https://github.com/Neoteroi/BlackSheep/issues/256): add support
  for configuring names for routes, and for obtaining URLs by route name. Example:

  ```python
    from blacksheep.routing import URLResolver


    @app.router.get("/cats/{cat_id}", name="cat-detail")
    async def get_cat_detail(cat_id: int) -> Response:
        return Response(200)

    @app.router.get("/redirect")
    async def redirect_handler(url_resolver: URLResolver) -> Response:
        return redirect(url_resolver.url_for("cat-detail", cat_id="42"))
  ```

## [2.6.0] - 2026-02-15 :cupid:

- Add support for handling `FromText`, `FromFiles` in OpenAPI Documentation ([#546](https://github.com/Neoteroi/BlackSheep/issues/546)).
- **Significantly improve support for `multipart/form-data` forms** with memory-efficient streaming and file handling:
  - Add `Request.multipart_stream()` method for true streaming parsing of multipart data without buffering entire request body in memory, ideal for handling large file uploads and large text fields.
  - Refactor `Request.form()` and `Request.multipart()` to use `SpooledTemporaryFile` for memory-efficient file handling: small files (<1MB) are kept in memory, larger files automatically spill to temporary disk files.
  - Add `Request.dispose()` method to properly clean up `SpooledTemporaryFile` resources and prevent resource leaks when handling file uploads.
  - Add `FileBuffer` class wrapping `SpooledTemporaryFile` to provide a clean API for uploaded files with `read()`, `seek()`, `close()`, and `save_to()` methods.
  - Add `FormPart.stream()` async generator method to stream part data in chunks.
  - Add `save_to()` method to `FormPart`, `FileBuffer`, and `StreamedFormPart` for saving uploaded data to disk with automatic security validation via `ensure_in_cwd()` to prevent directory traversal attacks.
  - Add `FormPart.field()` class method as a convenience for creating form parts from string values without manual encoding (accepts `name`, `value`, optional `content_type` and `charset`).
  - Add `FormPart.from_file()` class method as a convenience for creating file upload parts that automatically opens files, detects MIME types from file extensions, and handles both file paths and pre-opened file handles.
  - `FormPart` instances provide better memory management and a cleaner API.
  - The framework automatically calls `Request.dispose()` at the end of each request-response cycle to clean up file resources.
- Fix [#501](https://github.com/Neoteroi/BlackSheep/issues/501); accept to overwrite default headers when using `TestClient`, contributed by @ticapix.
- Modify the `MultiPartFormData` to inherit `StreamedContent` and remove the immediate call to `write_multipart_form_data()` which loaded everything into memory.

> [!NOTE]
> Support for efficient handling of `multipart/form-data` was previously neglected as
> BlackSheep focused primarily on JSON-based Web APIs, Web Apps serving HTML and static
> files, and raw request body streaming for large uploads.
> This release improves support for this format, adding support for memory-efficient
> handling of `multipart/form-data`, both when parsing on the server-side and
> when writing payloads for the BlackSheep HTTP Client, through the `MultiPartFormData`
> content class.

## [2.5.1] - 2026-01-30 :wheel:

- Fix problem in workflow and the PyPy distribution wheels.

## [2.5.0] - 2026-01-29 :copilot:

- Add native HTTP/2 support to the HTTP client with automatic protocol detection
  via ALPN (Application-Layer Protocol Negotiation). The client now automatically
  uses HTTP/2 when the server supports it, with seamless fallback to HTTP/1.1.
- Add new `HTTP2Connection` class using the `h2` library for HTTP/2 protocol handling.
- Add new `HTTP11Connection` class using the `h11` library for consistent HTTP/1.1 handling.
- Both connection types use `asyncio.open_connection` streams for a unified architecture.
- HTTP/2 connections support stream multiplexing, allowing multiple concurrent requests
  over a single TCP connection.
- Add `http2` parameter to `ClientSession` (defaults to `True`) to control HTTP/2 usage.
- Protocol detection is performed once per host and cached for efficiency.
- Add `h2>=4.0.0,<5.0.0` as a new dependency.
- **Refactor HTTP/1.1 client implementation** to use the `h11` library instead of
  custom request writing methods from `blacksheep.scribe`. This provides a more
  robust and standards-compliant HTTP/1.1 state machine, and creates consistency
  with the HTTP/2 implementation pattern.
- The new `HTTP11Connection` class replaces the `asyncio.Protocol`-based approach
  with a streams-based implementation.
- Remove the legacy `ClientConnection` class.
- Both HTTP/1.1 and HTTP/2 implementations follow the same architectural pattern.
- Remove the option of passing the event loop to the constructor of client classes.
- Stop using `httptools` for anything.
- Correct bugs in the code serving static files: `HTTP 304` should not be returned for
  `Range` requests, and handling of ranges.

## [2.4.6] - 2026-01-13

- Fix CRLF injection vulnerability in the BlackSheep HTTP Client, reported by Jinho Ju (@tr4ce-ju).
- Add a `SECURITY.md` file.
- Fix [#646](https://github.com/Neoteroi/BlackSheep/issues/646).
- Modify the `Cookie` `repr` to not include the value in full, as it can contain secrets
  that would leak in logs.
- Improve type annotations for several modules, by @tyzhnenko.

## [2.4.5] - 2025-11-15 :mount_fuji:

- Fix [#636](https://github.com/Neoteroi/BlackSheep/issues/636).

## [2.4.4] - 2025-11-15 :mount_fuji:

- Introduce `MiddlewareList` and `MiddlewareCategory` to simplify middleware management
  and ordering of middlewares (see [#620](https://github.com/Neoteroi/BlackSheep/issues/620)).
  Middlewares are now automatically sorted by category (`INIT, SESSION, AUTH, AUTHZ, BUSINESS, MESSAGE`)
  and optional priority within each category. This ensures proper execution order (e.g.,
  CORS before authentication, authentication before authorization) without requiring
  developers to manually manage middleware insertion order. The system maintains backward
  compatibility while providing a more intuitive and error-resistant approach to
  middleware configuration. The same improvement is applied both to the `Application`
  and to the `ClientSession` classes.
- Add support for `list[str]` as a value for `no-cache` and `private` directives in
  code handling cache control headers, by @karpetrosyan.
- Fix bug [#619](https://github.com/Neoteroi/BlackSheep/issues/619), that caused
  surprising behavior (requiring an explicit fallback or catch-all route to handle web
  requests that didn't match any route, otherwise middlewares would be bypassed for the
  defined `NotFound` exception handler).
- Change the text of `Bad Request` response body when the input from the client causes
  a `TypeError` when trying to bind to an instance of the expected type (it reduces the
  amount of details sent to the client).
- Improve the user experience by ignoring extra properties in request body by default,
  when mapping to user-defined dataclasses, Pydantic v2 models, or classes
  (see [#614](https://github.com/Neoteroi/BlackSheep/issues/614)). Previously, extra
  properties were not ignored by default and required the user to explicitly code their
  input classes to allow extra properties. This is also done for sub-properties, lists,
  and dictionaries. The user can still control how exactly input bodies from clients are
  converted using custom binders or altering
  `blacksheep.server.bindings.class_converters`.
- Add support for specifying OpenAPI tags for controllers. This simplifies handling tags
  for documentation ([#616](https://github.com/Neoteroi/BlackSheep/issues/616)).
- Improve the build matrix to build wheels for `arm64` architecture for Linux and
  Windows, and use `cibuildwheel` for Ubuntu and Windows, by @bymoye and @RobertoPrevato.
- Update type annotations to Python >= 3.10.
- Fix bug that would prevent union types described using pipes from being properly
  represented in OpenAPI specification.
- Add support for alternative programming-style naming for generic types in OpenAPI
  specification files. When enabled, type names use underscore notation closer to
  actual type annotations (e.g., `PaginatedSet_Address` instead of
  `PaginatedSetOfAddress`, `Dict_str_int` instead of `DictOfstrAndint`). This can be
  controlled via the `programming_names` parameter in `DefaultSerializer` or the
  `APP_OPENAPI_PROGRAMMING_NAMES` environment variable, setting it to a truthy value
  ('1' or 'true').
- Make `EnvironmentSettings` read-only, refactor to not use `dataclass`.
- Attach `EnvironmentSettings` to the `Application` object for runtime inspection, which
  is useful for: transparency and debugging, testing
  (`assert app.env_settings.force_https is True`), health check endpoints or admin tools
  can expose configuration.
- Add `HTTPSchemeMiddleware` to set request scheme when running behind reverse
  proxies or load balancers with TLS termination.
  See [#631](https://github.com/Neoteroi/BlackSheep/issues/631).
- Add support for `APP_HTTP_SCHEME` environment variable to explicitly set the request
  scheme to `http` or `https`.
- Add support for `APP_FORCE_HTTPS` environment variable to force HTTPS scheme and
  automatically enable HSTS (HTTP Strict Transport Security) headers.
- Add automatic scheme middleware configuration via `configure_scheme_middleware()` -
  applied during application startup when either `APP_HTTP_SCHEME` or `APP_FORCE_HTTPS`
  is set.
- `EnvironmentSettings` now includes `http_scheme` and `force_https` properties that are
  automatically populated from environment variables.
- Request scheme is now automatically configured based on environment settings, to
  simplify correct URL generation in proxied environments (e.g. OIDC redirections).
- Improve the `generate_secret` to use `secrets.token_urlsafe(48)` by default.
- Improve `OpenIDSettings`, `CookieAuthentication`, and `AntiForgeryHandler` to handle
  secrets using the `Secret` class from `essentials.secrets`. Passing secrets as `str`
  directly issues a deprecation warning and won't be supported in `2.5.x` or `2.6.x`.
- Add support for annotated types in `OpenAPIHandler` return types, by @tyzhnenko. This
  feature is important to support automatic generation of OpenAPI Documentation when
  returning instances of `Response`  (e.g. `Annotated[Response, ProductDetails]`).

## [2.4.3] - 2025-10-19 :musical_keyboard:

- Add Python `3.14` and remove `3.9` from the build matrix.
- Drop support for Python `3.9` (it reached EOL in October 2025).
- Fix bug [#605](https://github.com/Neoteroi/BlackSheep/issues/605), that
  prevented the `JWTBearerAuthentication` scheme from being documented
  properly in OpenAPI Specification files.
- Deprecate the `auth_mode` parameter for the `JWTBearerAuthentication`
  constructor, and add a new `scheme` parameter that will replace it.
- Improve the code to not require returning an empty `Identity()` object in
  authentication handlers when authentication is not successful.
- Upgrade `GuardPost` to `1.0.4`, as it includes improved features and a
  built-in strategy to protect against brute-force authentication attempts (opt-in).
- Upgrade `pydantic` to a version supported by Python 3.14.
- Fix regression causing an import error when trying to use OpenAPI features without
  installing dependencies for JWT validation [#606](https://github.com/Neoteroi/BlackSheep/issues/606).
- Add verification step to the main workflow to verify that basic functionalities work
  also when not having optional dependencies.
- Remove support for Pydantic v1 in Python 3.14.

## [2.4.2] - 2025-10-04 :large_blue_diamond:

- Add significant improvements to authentication and authorization features.
- Add built-in support for **API Key Authentication**.
- Add built-in support for **Basic Authentication**.
- Add built-in support for **JWT Bearer authentication** validating JWTs signed using
  **symmetric encryption** (previously the built-in classes only supported using
  asymmetric encryption to validate JWTs).
- Improve the `JWTBearerAuthentication` class to support validating JWTs with both
  asymmetric and symmetric encryption.
- Improve the code that generates OpenAPI Documentation to automatically include
  security `securitySchemes` and `security` sections by `Authentication` handlers
  configured in the application. The feature can be extended with user-defined
  authentication handlers.
- Improve the `@auth` decorator to support specifying **sufficient roles** to
  authorize requests (`@auth(roles=["admin"])`).
- Upgrade `GuardPost` to `1.0.3`, as it includes improved features to handle roles and
  JWT validation using symmetric encryption.
- Upgrade `essentials` to `1.1.8` as it includes a `Secret` class to handle
  secrets in code. This class is used for safe handling of secrets in API Keys,
  Basic Credentials, and symmetric encryption for JWT Bearer authentication. It
  will be used in the future in all circumstances where BlackSheep code needs
  user-defined secrets.
- Remove the code that required four env variables to be configured for the
  **OTLP** exporter (in the `use_open_telemetry_otlp` function), because it
  didn't cover legitimate use cases supported by the
  [**OpenTelemetry SDK**](https://opentelemetry.io/docs/languages/sdk-configuration/otlp-exporter/).
  It is responsibility of the developers to configure env variables according
  to their preference for **OTLP**.
- The framework has been tested for `cryptography>=46.0.0` and therefore update
  the dependency to `cryptography>=45.0.2,<47.0.0`.

> [!TIP]
>
> For a tutorial on OTLP and how it can be used with BlackSheep and an
> OpenTelemetry Collector self-hosted in Kubernetes, see:
> https://robertoprevato.github.io/K8sStudies/k3s/monitoring/#test-sending-telemetries-from-an-application

Example:

```python
"""
uvicorn apitest:app --port 44777

curl http://127.0.0.1:44777 -H "X-API-Key: Foo"
"""

from dataclasses import dataclass

from essentials.secrets import Secret
from openapidocs.v3 import Info

from blacksheep import Application, get
from blacksheep.server.authentication.apikey import APIKey, APIKeyAuthentication
from blacksheep.server.authentication.basic import BasicAuthentication, BasicCredentials
from blacksheep.server.authorization import auth, allow_anonymous
from blacksheep.server.openapi.v3 import OpenAPIHandler

app = Application()


admin_credentials = BasicCredentials(
    username="admin",
    password=Secret("$ADMIN_PASSWORD"),  # Obtained from ADMIN_PASSWORD env var
    roles=["admin"],
)

print(admin_credentials.to_header_value())

app.use_authentication().add(
    APIKeyAuthentication(
        APIKey(
            secret=Secret("$API_SECRET"),  # Obtained from API_SECRET env var
            roles=["user"],
        ),
        param_name="X-API-Key",
    )
).add(BasicAuthentication(admin_credentials))

app.use_authorization()


# See the generated docs and how they include security sections
docs = OpenAPIHandler(info=Info(title="Example API", version="0.0.1"))
docs.bind_app(app)


@dataclass
class Foo:
    foo: str


@allow_anonymous()
@get("/")
async def get_foo() -> Foo:
    return Foo("Hello!")


@auth()
@get("/claims")
async def get_claims(request):
    return request.user.claims


@auth(roles=["admin"], authentication_schemes=["Basic"])
@get("/for-admins")
async def for_admins_only(request):
    return request.user.claims


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, port=44777)
```

## [2.4.1] - 2025-09-28

- Correct bug in controller inheritance that would prevent argument types and
  return type hints from working as expected ([#594](https://github.com/Neoteroi/BlackSheep/pull/594)).
  By @martinmkhitaryan.
- Improve the code responsible of mapping input request parameters into
  instances of desired types. Change the inner workings of
  `blacksheep.server.bindings` to make the code more configurable and easier to
  maintain.
- Add support for `StrEnum` and `IntEnum` to binders for request handlers'
  parameters. See [#588](https://github.com/Neoteroi/BlackSheep/issues/588).
  Enums can be mapped by key and by value. The class that matches `StrEnum`
  make _case sensitive_ checks; override the `__missing__` method of your
  user-defined enums to support case insensitive checks; or define a custom
  `StrEnumConverter` class. This feature requires `Python >= 3.11`.
- Add support for `Literal` to binders for request handlers'
  parameters. See [#588](https://github.com/Neoteroi/BlackSheep/issues/588).
  String literals are _case sensitive_ by default.
- **Minor breaking change**. Remove the dependency on `python-dateutil`
  ([#544](https://github.com/Neoteroi/BlackSheep/issues/544)), which was always
  used to parse input `datetime` parameters. The datetime parsing logic is
  replaced with a function that only supports the most common ISO formats:
  `%Y-%m-%dT%H:%M:%S.%f`, `%Y-%m-%dT%H:%M:%S`, `%Y-%m-%d`, and is much more
  performant for such formats. The new code API offers a simple way to keep
  using `python-dateutil` for those who desire doing so.
- Fix erroneous assumption when parsing a request body declared as `bytes`.
  When the declared requested input body is `bytes`, the framework has been
  corrected to not require URL-safe base64 encoded data, and to read the input
  body as-is.
- Add support for defining `convert` functions in custom `BoundValue` classes
  that are used to convert Python objects from parsed JSON into more specific
  classes.
- Correct bug that prevented request body input to be mapped properly to
  a `list` using the default logic.
- Upgrade `pytest-asyncio` to the latest version. Fix [#596](https://github.com/Neoteroi/BlackSheep/issues/596).
- Fix a Cython segmentation fault happening when the user defines an exception handler
  with a wrong signature ([#592](https://github.com/Neoteroi/BlackSheep/issues/592)),
  or that contains a bug and causes exceptions itself.
  Replace the Application `exception_handlers` dictionary with a user defined
  dictionary that validates values, and change a piece of code that caused
  a recursive error when an exception handler itself was buggy.
- Add support for specifying the status code in view functions
  ([#591](https://github.com/Neoteroi/BlackSheep/issues/591)).
- Fix `license` field in `pyproject.toml`.

## [2.4.0] - 2025-06-22

- **SOME BREAKING CHANGES**. Modify the built-in sessions to support any kind
  of storage for the session information. It still defaults to storing sessions
  in cookies, but allows defining a custom `SessionStore` to store information
  where desired.
- Remove `charset-normalizer` dependency. This library was used only when a
  `UnicodeDecodeError` exception occurred when parsing the body of a web
  request. This can happen in two circumstances: when the client sends a
  payload specifying the wrong encoding in the `Content-Type` request header,
  or when the client sends a payload that is not `UTF-8` encoded and without
  specifying the charset encoding.
- Now the framework always returns `Bad Request` with a useful error message
  in the response payload, in the circumstances described in the point above.
- Correct bug in the `parse_charset` function that prevented proper parsing and
  optimal handling of input encodings different than `UTF8`. Parsing still
  worked in this case because of the automatic fallback to
  `charset-normalizer`.
- Correct the output of `request.charset` when the charset is obtained from the
  'Content-Type' request header.

## [2.3.2] - 2025-06-17 :telescope:

- Add built-in features to enable `OpenTelemetry` logging for all web requests
  and exceptions, based on the examples provided in the
  [BlackSheep-Examples](https://github.com/Neoteroi/BlackSheep-Examples/tree/main/otel)
  repository.
- Fix #577. Server-Sent Events should be written with `\n` instead of `\r\n`.

## [2.3.1] - 2025-05-20 :racehorse:

- Add support for [`PyPy`](https://pypy.org/), adding a pure-Python fallback
  for all `Cython` modules.
- Fix [#539](https://github.com/Neoteroi/BlackSheep/issues/539). Make
  `httptools` an optional dependency, to support [`PyPy`](https://pypy.org/).
- Modify `url.pyx` to remove the dependency on `httptools`.
- Modify the HTTP Client implementation in BlackSheep to
  not be tightly coupled with `httptools` for the response parsing logic, and
  include built-in support for `h11`.
- **MINOR BREAKING CHANGE**. Since `httptools` is not installed by default, the
  BlackSheep **client** requires either `httptools` or `h11` to be installed, as it
  does not implement its own parsing logic for HTTP responses. This affects
  only the HTTP client.
- Upgrade dependencies (see `pyproject.toml` for more information).
- Include a pure-Python wheel in the distribution package, and run tests
  with **PyPy 3.11**.
- Fix [#559](https://github.com/Neoteroi/BlackSheep/issues/559), which is a
  performance regression introduced in `2.3.0`. Remove support for Pydantic v1
  `validate_arguments` decorator (added in 2.3.0), which caused the regression.
  Pydantic's v2 `validate_call` supports async and does not require specific code.

## [2.3.0] - 2025-05-10 :sun_behind_small_cloud:

> [!IMPORTANT]
>
> This release, like the previous one, includes some breaking changes to the
> public code API of certain classes, hence the bump in version from `2.2.0` to
> `2.3.0`. The breaking changes aim to improve the user experience (UX) when
> using `Controllers` and registering routes. In particular, they address
> issues [#511](https://github.com/Neoteroi/BlackSheep/issues/511) and
> [#540](https://github.com/Neoteroi/BlackSheep/issues/540). The scope of the
> breaking changes is relatively minor, as they affect built-in features that
> are *likely* not commonly modified: removes the `prepare_controllers` and the
> `get_controller_handler_pattern` from the `Application` class, transferring
> them to a dedicated `ControllersManager` class. Additionally, the `Router`
> class has been refactored to work consistently for request handlers defined
> as _functions_ and those defined as _Controllers' methods_.
>
> The _Router_ now allows registering all request handlers without evaluating
> them immediately, postponing duplicate checks, and introduces an
> `apply_routes` method to make routes effective upon application startup.
> This change is necessary to support using the same functions for both
> _functions_ and _methods_, addressing issue [#540](https://github.com/Neoteroi/BlackSheep/issues/540),
> improving UX, and eliminating potential confusion caused by having two
> sets of decorators (`get, post, put, etc.`) that behave differently. While
> the two sets of decorators are still maintained to minimize the impact of
> breaking changes, the framework now supports using them interchangeably.
>
> While breaking changes may cause inconvenience for some users, I believe the
> new features in this release represent a significant step forward.
> Now Controllers support routes inheritance! This is an important feature that
> was missing so far in the web framework.

- Fix [#511](https://github.com/Neoteroi/BlackSheep/issues/511). Add support
  for inheriting endpoints from parent controller classes, when subclassing
  controllers. Example:

```python
from blacksheep import Application
from blacksheep.server.controllers import Controller, abstract, get

app = Application()


@abstract()
class BaseController(Controller):
    @get("/hello-world")
    def index(self):
        # Note: the route /hello-world itself will not be registered in the router,
        # because this class is decorated with @abstract()
        return self.text(f"Hello, World! {self.__class__.__name__}")


class ControllerOne(BaseController):
    route = "/one"
    # /one/hello-world


class ControllerTwo(BaseController):
    route = "/two"
    # /two/hello-world

    @get("/specific-route")  # /two/specific-route
    def specific_route(self):
        return self.text("This is a specific route in ControllerTwo")
```

- Add a new `@abstract()` decorator that can be applied to controller classes to skip
  routes defined in them; so that only their subclasses will have the routes
  registered, prefixed by their own prefix).
- **BREAKING CHANGE**. Refactor the `Application` code to encapsulate in a
  dedicated class functions that prepare controllers' routes.
- **BREAKING CHANGE**. Refactor the `Router` class to handle consistently
  request handlers defined using _functions_ and controllers' class _methods_
  (refer to the note above for more information).
- Fix [#498](https://github.com/Neoteroi/BlackSheep/issues/498): Buffer reuse
  and race condition in `client.IncomingContent.stream()`, by @ohait.
- Fix [#365](https://github.com/Neoteroi/BlackSheep/issues/365), adding support
  for Pydantic's `@validate_call` and `@validate_arguments` and other wrappers
  applied to functions before they are configured as request handlers.
  Contribution by @aldem, who reported the issue and provided the solution.
- To better support `@validate_call`, configure automatically a default
  exception handler for `pydantic.ValidationError` when Pydantic is installed.
- Fix [#550](https://github.com/Neoteroi/BlackSheep/issues/550). Ensure that
  all generated `$ref` values contain only [allowed characters](https://swagger.io/docs/specification/v3_0/using-ref/).
- Fix [#484](https://github.com/Neoteroi/BlackSheep/issues/484). Improve the
  implementation of Server-Sent Events (SSE) to support sending data in any
  shape, and not only as JSON. Add a `TextServerSentEvent` class to send plain
  text to the client (this still escapes new lines!).
- Modify the `is_stopping` function to emit a warning instead of raising a
  `RuntimeError` if the env variable `APP_SIGNAL_HANDLER` is not set to a
  truthy value.
- Improve the error message of the `RouteDuplicate` class.
- Fix [#38](https://github.com/Neoteroi/BlackSheep-Docs/issues/38) for notations that
  are available since Python 3.9 (e.g. `list[str]`, `set[str]`, `tuple[str]`).
- Fix [a regression](https://github.com/Neoteroi/BlackSheep/issues/538#issuecomment-2867564293)
  introduced in `2.2.0` that would prevent custom `HTTPException`handlers from
  being used when the user configured a catch-all `Exception` handler
  (**this practice is not recommended; let the framework handle unhandled exceptions
  using `InternalServerError` exception handler**).
- Add a `Conflict` `HTTPException` to `blacksheep.exceptions` for `409`
  [response code](https://developer.mozilla.org/en-US/docs/Web/HTTP/Reference/Status/409).
- Improve the test code to make it less verbose.

## [2.2.0] - 2025-04-28 🎉

- Fix [#533](https://github.com/Neoteroi/BlackSheep/issues/533). **A feature
  that was requested several times in the past!** Add support for delegating
  the generation of OpenAPI schemas for types to external libraries and
  completely relies on schemas generated by **Pydantic** when working with
  `pydantic.BaseModel`.
- Add support for handling **Pydantic**
  [dataclasses](https://docs.pydantic.dev/latest/concepts/dataclasses/) when
  generating OpenAPI documentation.
- Add the possibility to control the `Serializer` class used to generate the
  _dict_ object of the OpenAPI Specification and to serialize it to **JSON**
  and **YAML**. This grants the user full control over the OpenAPI
  Specification, and enables more scenarios as users can modify the
  specification object comfortably and as they need. To use, pass a
  `serializer` parameter to the `OpenAPIHandler`'s constructor.
- Generates OpenAPI Specification with version `3.1.0` instead of `3.0.3`.
- Update `essentials-openapi` dependency to version `>=1.2.0`.
- Fix [#541](https://github.com/Neoteroi/BlackSheep/issues/541). Correct the
  type hint for the Jinja loader to use the abstract interface `BaseLoader`.
- Fix [#517](https://github.com/Neoteroi/BlackSheep/issues/517). Add support
  for any HTTP method when writing HTTP requests, not only for the most common
  methods.
- Fix [#529](https://github.com/Neoteroi/BlackSheep/issues/529). Add missing
  Jinja2 dependency in the `full` package.
- Fix type annotation in `messages.pyi`, by @bymoye.
- Add support for mapping types in OpenAPI Documentation, by @tyzhnenko.
- Improve `blacksheep/server/normalization.py` to bind any subclass of
  `Identity` using the `request.user` rather than just `User` and `Identity`
  exactly, by @bymoye.
- Add new UI provider for OpenAPI Documentation, for [Scalar
  UI](https://github.com/scalar/scalar), by @arthurbrenno and @bymoye.
- Correct the `ReDocUIProvider` to support a custom `favicon`.
- Fix [#538](https://github.com/Neoteroi/BlackSheep/issues/538). The
  `Application` object can now use both `Type` keys and `int` keys when
  applying the default _Not Found_ exception handler and the _Internal Server
  Error_ exception handler.
- **BREAKING CHANGE.** When an _unhandled_ exception occurs, user-defined
  exception handlers for _Internal Server Error_ status now always receive an
  instance of `InternalServerError` class, containing a reference to the source
  exception. Previously, user-defined internal server error handlers would
  **erroneously** receive any type of unhandled exception. If you defined your
  own exception handler for _InternalServerError_ or for _500_ status and you
  applied logic based on the type of the unhandled exception, update the code
  to read the source unhandled exception from `exc.source_error`.
- **BREAKING CHANGE.** Fix bug that would prevent `show_error_details` from
  working as intended when a user-defined `InternalServerError` exception
  handlers was defined. When `show_error_details` is enabled, any unhandled
  exception is handled by the code that produces the HTML document with error
  details and the stack trace of the error, even if the user configured an
  exception handler for internal server errors (using _500_ or
  _InternalServerError_ as keys). This is a breaking change if you made the
  mistake of running a production application with `show_error_details`
  enabled, and exception details are hidden using a custom _500_ exception
  handler.
- Improve type annotations for `get_files_to_serve` and
  `get_files_list_html_response`.
- The `TextBinder` is made a subclass of _BodyBinder_. This is correct and
  enables validation of handler signature and better generation of OpenAPI
  documentation. This binder was always about reading the request body as plain
  text.
- Modify `pyproject.toml` to specify `requires-python = ">=3.8"` instead of
  `requires-python = ">=3.7"`.
- Update the error message of the `AmbiguousMethodSignatureError` to make it
  clearer and offer a better user experience.
- Update the default message of the _InternalServerError_ class to be _Internal
  Server Error_ instead of _Internal server error._.

## [2.1.0] - 2025-03-23

- Remove support for Python 3.8, by @bymoye.
- Fix a bug in the `ClientSession`, happening when the server returns a response
  body without specifying `Content-Length` and without specifying a
  `Transfer-Encoding`.
- Fix a bug in the `ClientSession`, happening when a server closes the
  connection, and the response content is not set as completed.
- Add a default `User-Agent` to web requests sent using the `ClientSession`,
  the user agent is: `python-blacksheep/{__version__}`.
- Add an async method `raise_for_status` to the `Response` object, which raises
  an exception of type `FailedRequestError` if the response status is not in
  the range **200-299**. The method is asynchronous because in case of failure
  it waits for the response body to be downloaded, to include it in the raised
  exception.
- Add support for specifying a prefix for the `Router`, and for configuring a
  global prefix for all routes using the env variable `APP_ROUTE_PREFIX`.
  If specified, the prefix is applied to all routes registered in the
  application router. The prefix is used automatically by the
  `serve_files` method, the `get_absolute_url_to_path` method, and by the
  OpenAPI UI feature, to serve documentation to the correct path.
  This feature is useful when exposing applications behind proxies using
  path based routing, to maintain the same path between the proxy server and
  the BlackSheep application. This is an alternative approach to the one used
  by the `root_path` offered by `ASGI` (still supported in `BlackSheep`).
  ASGI `root_path` and route prefix in BlackSheep are alternative ways to
  address the same issue, and should not be used together.
- Improve the OpenAPI UI to support router prefixes, and fetching the
  specification file using relative links.
- Upgrade to `Cython` to `3.0.12` in the GitHub Workflow.
- Handle setuptools warning: _SetuptoolsDeprecationWarning: License classifiers are deprecated_.
- Improve `pyproject.toml` to use `tool.setuptools.packages.find`.
- Add the missing "utf8" encoding to the `request.path` property decode call.
- Add a middleware to handle automatic redirects from URLs that do not end with
  a "/" towards the same path with a trailing slash. This is useful for
  endpoints that serve HTML documents, to ensure that relative URLs in the
  response body are correctly resolved
  (`from blacksheep.server.redirects import get_trailing_slash_middleware`).
- Add a built-in strategy to handle startup errors and display an error page
  when an application fails during initialization, in
  `blacksheep.server.diagnostics.get_diagnostic_app`. Error details are not
  displayed by default, but can be displayed setting the environment variable
  `APP_SHOW_ERROR_DETAILS` to a value such as `1` or `true`.
- Use `asyncio_mode=auto` for `pytest` (remove `@pytest.mark.asyncio` decorators).
- Use `Python 3.12` to publish the package, in the GitHub Workflow.
- Modify the `Application` object to instantiate requests in a dedicated method
  `instantiate_request`. This is to better support code that modifies how
  incoming requests are created.
- Modify the `OpenAPIHandler` class to support specifying the list of `Server`
  objects in the constructor.
- Update `essentials-openapi` pinned version, by @stollero.
- Bump jinja2 from 3.1.4 to 3.1.6.
- Bump cryptography from 44.0.0 to 44.0.1.
- Remove `py` from the list of dependencies in `requirements.txt`.
- Correct some docstrings.

## [2.0.8] - 2025-01-25

- Add Python 3.13 to the build matrix and several maintenance fixes, by @waketzheng.
- Fix type error in `blacksheep/server/compression.py` `is_handled_encoding`;
  contributed by @bymoye and @ChenyangGao.
- Fix issue where the host is not the proxy address when there is a proxy by
  @ChenyangGao.
- Bump up action versions: actions/checkout@v1 -> v4, actions/setup-python@v4 -> v5
  by @waketzheng.
- Upgrade dependencies by @waketzheng.
- Handle the bytes type during build OpenAPI Specification, by @tyzhnenko.
- Exclude Accept, Content-type and Authorization header from OpenAPI docs, by @ticapix.
- Fix OpenAPI v3 issue (#492) by @mmangione.
- Set content-type header in TestSimulator (#502), by @tyzhnenko.
- Added support for WebSocket in TestClient, by @Randomneo.

## [2.0.7] - 2024-02-17 :tulip:

- Fixes bug [#38](https://github.com/Neoteroi/BlackSheep-Docs/issues/38),
  to support properly `list[T]` and `tuple[T]` when defining query string
  parameters. Reported by @ranggakd.
- Passes annotated origin type to build OpenAPI docs (#475), by @tyzhnenko.
- Fixes #481, disabling signal handling by default to avoid negative side
  effects. Handling signals is now opt-in and can be achieved using the env
  variable `APP_SIGNAL_HANDLER=1`. The `is_stopping` function is modified to
  work only when the option is enabled. Issue reported by @netanel-haber.
- Upgrades `black` version and format files accordingly.

## [2.0.6] - 2024-01-17 :kr: :heart:

- Adds built-in support for [Server-Sent events](https://developer.mozilla.org/en-US/docs/Web/API/Server-sent_events).
- Adds a function to detect when the server process is terminating because it
  received a `SIGINT` or a `SIGTERM` command
  (`from blacksheep.server.process import is_stopping`).
- Adds support for request handler normalization for methods defined as
  asynchronous generators. This feature is enabled by default only for
  ServerSentEvents, but can be configured for user defined types.
- Raises exception when the default router is used to register routes, but not
  associated to an application object. Fixes [#470](https://github.com/Neoteroi/BlackSheep/issues/470).

Refer to the [BlackSheep documentation](https://www.neoteroi.dev/blacksheep/server-sent-events/)
and to the [examples repository](https://github.com/Neoteroi/BlackSheep-Examples/tree/main/server-sent-events) for more information on server-sent events support.

## [2.0.5] - 2024-01-12 :pie:

- Fixes [#466](https://github.com/Neoteroi/BlackSheep/issues/466), regression
  introduced in 2.0.4 when using sub-routers, reported by @ruancan.

## [2.0.4] - 2023-12-31 :fireworks:

- Adds a `is_disconnected()` method to the `Request` class, similar to the one
  available in `Starlette`, which answers if the ASGI server published an
  `http.disconnected` message for a request.
  Feature requested by @netanel-haber in [#452](https://github.com/Neoteroi/BlackSheep/issues/452).
- Makes the `receive` callable of the `ASGI` request accessible to Python code,
  through the existing `ASGIContent` class. The `receive` property was already
  included in `contents.pyi` file and it was wrong to keep `receive` private
  for Cython code.
- Removes `consts.pxi` because it used a deprecated Cython feature.
- Upgrades the versions of Hypercorn and uvicorn for integration tests.
- Removes the unused "active" property defined in the `Response` class.
- Fixes #455, reported by @Klavionik. This error caused the WebSocket handler
  to erroneously return an instance of BlackSheep response to the underlying
  ASGI server, causing an error to be logged in the console.
- Updates type annotations in the `Application` class code to be more explicit
  about the fact that certain methods must return None (return in __call__ is
  used to interrupt code execution and not to return objects).
- Improves the normalization logic to not normalize the output for WebSocket
  requests (as ASGI servers do not allow controlling the response for WebSocket
  handshake requests).
- Improves the normalization logic to not normalize request handlers that are
  valid as they are, as asynchronous functions with a single parameter
  annotated as Request or WebSocket.
- Fixes #421 reported by @mohd-akram, causing handled exceptions to be logged
  like unhandled, when defining exception handlers using subclasses.
- Removes wrong type annotations in two functions in `blacksheep.utils`.

## [2.0.3] - 2023-12-18 :gift:

- Fixes #450, about missing `Access-Control-Allow-Credentials` response header
  in CORS responses after successful pre-flight requests. Reported by @waweber

## [2.0.2] - 2023-12-15 :christmas_tree:

- Upgrades default SwaggerUI files to version 5, by @sinisaos
- Fixes #427, handling WebSocket errors according to ASGI specification, by @Klavionik
- Adds support for custom files URLs for ReDoc and Swagger UI, by @joshua-auchincloss

## [2.0.1] - 2023-12-09 :mount_fuji:

- Fixes #441 causing the `refresh_token` endpoint for OpenID Connect
  integrations to not work when authentication is required by default.
- Fixes #443, raising a detailed exception when more than one application is
  sharing the same instance of `Router`
- Fixes #438 and #436, restoring support for `uvicorn` used programmatically
  and reloading the application object more than once in the same process.

## [2.0.0] - 2023-11-18 :mage_man:

- Releases v2 as stable.
- Removes the `route` method from the `Application` class, and move it to the
  `Router` class to be consistent with other methods to register request
  handlers.
- Removes `ClientConnectionPool` and `ClientConnectionPools` aliases.

## [2.0a12] - 2023-11-17 :fallen_leaf:

- Adds support for Python 3.12, by @bymoye
- Replaces `pkg_resources` with `importlib.resources` for all supported Python
  versions except for `3.8`.
- Runs tests against Pydantic `2.4.2` instead of Pydantic `2.0` to check
  support for Pydantic v2.
- Upgrades dependencies.
- Adds `.webp` and `.webm` to the list of extensions of files that are served
  by default.

## [2.0a11] - 2023-09-19 :warning:

- Resolves bug in `2.0a10` caused by incompatibility issue with `Cython 3`.
- Pins `Cython` to `3.0.2` in the build job.

## [2.0a10] - 2023-08-21 :broccoli:

- Add support for `.jinja` extension by @thearchitector.
- Makes the `.jinja` extension default for Jinja templates.

## [2.0a9] - 2023-07-14

- Fixes bug #394, causing the `Content` max body size to be 2147483647.
  (C int max value). Reported and fixed by @thomafred.

## [2.0a8] - 2023-07-02

- Add support for `StreamedContent` with specific content length; fixing
  [#374](https://github.com/Neoteroi/BlackSheep/issues/374) both on the client
  and the server side.
- Fix [#373](https://github.com/Neoteroi/BlackSheep/issues/373), about missing
  closing ASGI message when an async generator does not yield a closing empty
  bytes sequence (`b""`).
- Make version dynamic in `pyproject.toml`, simplifying how the version can be
  queried at runtime (see [#362](https://github.com/Neoteroi/BlackSheep/issues/362)).
- Fix [#372](https://github.com/Neoteroi/BlackSheep/issues/372). Use the ASGI
  scope `root_path` when possible, as `base_path`.
- Fix [#371](https://github.com/Neoteroi/BlackSheep/issues/371). Returns status
  403 Forbidden when the user is authenticated but not authorized to perform an
  action.
- Fixes `TypeError` when writing a request without host header.
- Add support for `Pydantic` `v2`: meaning feature parity with support for
  Pydantic v1 (generating OpenAPI Documentation).
- Add support for `Union` types in sub-properties of request handlers input and
  output types, for generating OpenAPI Documentation, both using simple classes
  and Pydantic [#389](https://github.com/Neoteroi/BlackSheep/issues/389)

## [2.0a7] - 2023-05-31 :corn:

- Fixes bug in CORS handling when [multiple origins are
  allowed](https://github.com/Neoteroi/BlackSheep/issues/364).
- Adds a `Vary: Origin` response header for CORS requests when the value of
  `Access-Control-Allow-Origin` header is a specific URL.
- Adds algorithms parameter to JWTBearerAuthentication constructor, by @tyzhnenko.
- Improves the code API to define security definitions in OpenAPI docs, by @tyzhnenko.
- Applies a correction to the auto-import function for routes and controllers.

## [2.0a6] - 2023-04-28 :crown:

- Adds support for automatic import of modules defined under `controllers` and
  `routes` packages, relatively to where the `Application` class is
  instantiated. Fix #334.
- Adds a `GzipMiddleware` that can be used to enable `gzip` compression, using
  the built-in module. Contributed by @tyzhnenko :sparkles:
- Improves how tags are generated for OpenAPI Documentation: adds the
  possibility to document tags explicitly and control their order, otherwise
  sorts them alphabetically by default, when using controllers or specifying
  tags for routes. Contributed by @tyzhnenko :sparkles:
- Adds a strategy to control features depending on application environment:
  `is_development`, `is_production` depending on `APP_ENV` environment
  variable. For more information, see [_Defining application
  environment_](https://www.neoteroi.dev/blacksheep/settings/#defining-application-environment).
- Makes the client `ConnectionPools` a context manager, its `__exit__` method
  closes all its `TCP-IP` connections.
- Improves exception handling so it is possible to specify how specific types
  of `HTTPException` must be handled (#342).
- Improves the error message when a list of objects if expected for an incoming
  request body, and a non-list value is received (#341).
- Replaces `chardet` and `cchardet` with `charset-normalizer`. Contributed by
  @mementum.
- Upgrades all dependencies.
- Adopts `pyproject.toml`.

## [2.0a5] - 2023-04-02 :fish:

- Adds support for user defined filters for server routes (`RouteFilter` class).
- Adds built-in support for routing based on request headers.
- Adds built-in support for routing based on request query parameters.
- Adds built-in support for routing based on host header value.
- Adds a `query.setter` to the `Request` class, to set queries using
  `dict[str, str | sequence[str]]` as input.
- The functions registered to application events don't need anymore to define
  the `app` argument (they can be functions without any argument).
- Adds `Cache-Control: no-cache, no-store' to all responses generated for the
  OpenID Connect flow.

## [2.0a4] - 2023-03-19 :flamingo:

- Adds `@app.lifespan` to support registering objects that must be initialized
  at application start, and disposed at application shutdown.
  The solution supports registering as many objects as desired.
- Adds features to handle `cache-control` response headers: a decorator for
  request handlers and a middleware to set a default value for all `GET`
  requests resulting in responses with status `200`.
- Adds features to control `cache-control` header for the default document
  (e.g. `index.html`) when serving static files;
  see [issue 297](https://github.com/Neoteroi/BlackSheep/issues/297).
- Fixes bug in `sessions` that prevented updating the session data when using
  the `set` and `__delitem__` methods;
  [scottrutherford](https://github.com/scottrutherford)'s contribution.

`@app.lifespan` example:

```python
from blacksheep import Application
from blacksheep.client.session import ClientSession

app = Application()


@app.lifespan
async def register_http_client():
    async with ClientSession() as client:
        print("HTTP client created and registered as singleton")
        app.services.register(ClientSession, instance=client)
        yield

    print("HTTP client disposed")


@app.router.get("/")
async def home(http_client: ClientSession):
    print(http_client)
    return {"ok": True, "client_instance_id": id(http_client)}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=44777, log_level="debug", lifespan="on")
```

## [2.0a3] - 2023-03-12 🥐

- Refactors the `ClientSession` to own by default a connections pool, if none
  is specified for it. The connections pool is automatically disposed when the
  client is exited, if it was created for the client.
- Makes the `ClientSession` more user friendly, supporting headers defined as
  `dict[str, str]` or `list[tuple[str, str]]`.
- Improves the type annotations of the `ClientSession`.
- Corrects a bug in the `ClientSession` that would cause a task lock when the
  connection is lost while downloading files.
- Corrects a bug in the `ClientSession` causing `set-cookie` headers to not be
  properly handled during redirects.
- Renames the client connection pool classes to remove the prefix "Client".
- Corrects bug of the `Request` class that would prevent setting `url` using a
  string instead of an instance of `URL`.
- Corrects bug of the `Request` class that prevented the `host` property from
  working properly after updating `url` (causing `follow_redirects` to not work
  properly in `ClientSession`.
- Upgrades the `essentials-openapi` dependency, fixing [#316](https://github.com/Neoteroi/BlackSheep/issues/316).
- Corrects the `Request` class to not generate more than one `Cookie` header
  when multiple cookies are set, to [respect the specification](https://www.rfc-editor.org/rfc/rfc6265#section-5.4).

## [2.0a2] - 2023-03-05 :shield:

- Refactors the classes for OpenID Connect integration to support alternative
  ways to share tokens with clients, and JWT Bearer token authentication out
  of the box, in alternative to cookie based authentication.
- It adds built-in support for storing tokens (`id_token`, `access_token`, and
  `refresh_token`) using the HTML5 Storage API (supportin `localStorage` and
  `sessionStorage`). Refresh tokens, if present, are automatically protected to
  prevent leaking. See [the OIDC
  examples](https://github.com/Neoteroi/BlackSheep-Examples/tree/main/oidc) for
  more information.
- Renames `blacksheep.server.authentication.oidc.BaseTokensStore` to `TokensStore`.
- Removes the `tokens_store` parameter from the `use_openid_connect` method;
  it is still available as optional parameter of the two built-in classes used
  to handle tokens.
- Replaces `request.identity` with `request.user`. The property `identity` is
  still kept for backward compatibility, but it will be removed in `v3`.
- Removes 'HtmlContent' and 'JsonContent' that were kept as alternative names
  for `HTMLContent` and `JSONContent`.

## [2.0a1] - 2023-02-17 :heart:

- Improves how custom binders can be defined, reducing code verbosity for
  custom types. This is an important feature to implement common validation of
  common parameters across multiple endpoints.
- Adds support for binder types defining OpenAPI Specification for their
  parameters.
- Fixes bug #305 (`ClientSession ssl=False` not working as intended).

## [2.0a0] - 2023-01-08 :hourglass_flowing_sand:

- Renames the `plugins` namespace to `settings`.
- Upgrades `rodi` to v2, which includes improvements.
- Adds support for alternative implementation of containers for dependency
  injection, using the new `ContainerProtocol` in `rodi`.
- Upgrades `guardpost` to v1, which includes support for
  dependency injection in authentication handlers and authorization requirements.
- Adds support for Binders instantiated using dependency injection. However,
  binders are still instantiated once per request handler and are still
  singletons.
- Adds a method to make the `Request` object accessible through dependency
  injection (`register_http_context`). This is not a recommended practice,
  but it can be desired in some circumstances.
- Removes the direct dependency on `Jinja2` and adds support for alternative
  ways to achieve Server Side Rendering (SSR) of HTML; however, `Jinja2` is still
  the default library if the user doesn´t specify how HTML should be rendered.
- Adds options to control `Jinja2` settings through environment variables.
- Removes the deprecated `ServeFilesOptions` class.

## [1.2.8] - 2022-10-27 :snake:
- Upgrades pinned dependencies to support Python 3.11
- Drops active support for Python 3.7 (it is not tested anymore in CI pipelines)
- Fixes #271 and #274

## [1.2.7] - 2022-05-15 :gemini:
- Fixes #257 (bug causing OpenAPI Documentation handler to fail on app start
  when using PEP 585)
- Adds support for PEP 604 (T | None)
- Corrects a bug related to handling of optional parameters and `nullable` value
  in schemas generated for OpenAPI Documentation V3
- Corrects the capitalization of "ApiController" to be "APIController", still
  keeping the first name for backward compatibility
- Verifies in tests that `Annotated` is supported by BlackSheep

## [1.2.6] - 2022-04-28 :candle:
- Fixes #248, #253
- Improves support for pydantic (fixes #249)
- Adds support for configuring the Internal Server Error 500 handler for
  unhandled exceptions (see #247)
- Adds built-in HSTS middleware to configure Strict-Transport-Security

## [1.2.5] - 2022-03-12 :dove:
- Improves WebSocket to handle built-in exception types: Unauthorized, HTTPException
- Adds built-in support for [Anti Forgery validation](https://www.neoteroi.dev/blacksheep/anti-request-forgery) to protect against Cross-Site Request Forgery (XSRF/CSRF) attacks
- Modifies the Request and Response classes to support weak references
- Adds the possibility to use `**kwargs` in view functions, returning HTML built
  using Jinja2
- Adds support for automatic handling of child application events when BlackSheep
  applications are mounted into a parent BlackSheep application
- Adds support for OpenAPI Documentation generated for children BlackSheep apps,
  when using mounts
- Corrects bugs that prevented mounted routes to work recursively in descendants
- Updates dependencies

## [1.2.4] - 2022-02-13 :cat:
- Modifies the `WebSocket` class to support built-in binders
- Re-exports the most common types from the `blacksheep` module to reduce
  the verbosity of import statements

## [1.2.3] - 2022-02-06 :cat2:
- Adds support for [WebSocket](https://www.neoteroi.dev/blacksheep/websocket/)

## [1.2.2] - 2021-12-03 :gift:
- Fixes wrong mime type in OpenAPI Documentation for the `form` binder (#212)
- Adds `OpenAPIEvents` to the class handling the generation of OpenAPI Documentation
- Updates default environment variable prefix for app secrets to be `APP_SECRET`
  instead of `APPSECRET` (also accepts the value without underscore for backward
  compatibility)
- Adds missing server import to `blacksheep/__init__.pyi`

## [1.2.1] - 2021-11-15 :shield:
- Adds built-in support for `JWT` bearer authentication, and validation
  of `JWTs` issued by identity providers implementing **OpenID Connect (OIDC)**
  discovery `/.well-known/openid-configuration` (more in general, for JWTs
  signed using asymmetric encryption and verified using public RSA keys)
- Adds built-in support for **OpenID Connect (OIDC)** **Authorization Code Grant**
  and **Hybrid** flows, which can be used to integrate with `OAuth` applications
- Adds built-in handling of `X-Forwarded` and `Forwarded` headers with
  validation, including handling of trusted hosts
- Adds a `TrustedHostsMiddleware` that can be used to validate hosts
- Adds methods to obtain the request full URL, handling forward headers
- Adds an extensibility point that enables sorting of middlewares before they
  are applied on the application
- Fixes #199
- Downgrades `httptools` dependency to version `>=0.2,<0.4`
- Adds some improvements to the `testing` module
- Upgrades `itsdangerous` to version `~=2.0.1`
- Deprecates the `encryptor` option for sessions, applies `itsdangerous`
  `Serializer` by default

## [1.2.0] - 2021-10-24 📦
- Includes `Python 3.10` in the CI/CD matrix
- Includes `Python 3.10` wheel in the distribution package
- Removes `orjson` development dependency when running tests
- Fixes a bug happening in the code generating OpenAPI Documentation when
  running `Python 3.10`

## [1.1.0] - 2021-10-23 👶
- Upgrades `httptools` dependency to version `0.3.0`
- Upgrades `python-dateutil` dependency to version `2.8.2`
- Upgrades `Jinja2` dependency to version `3.0.2`
- Modifies `setup.py` dependencies to be less strict (`~=` instead of `==`)

## [1.0.9] - 2021-07-14 🇮🇹
- Adds support for application mounts (see [discussion #160](https://github.com/Neoteroi/BlackSheep/discussions/160))
- Applies sorting of imports using `isort`, enforces linters in the CI pipeline
  with both `black` and `isort`
- Adds support for application events defined using decorators: `@app.on_start`,
  `@app.on_stop`
- Upgrades `Jinja2` dependency to version `3.0.1`
- Adds support to configure JSON serializer and deserializer globally
  for the web framework (#138), thus adding support for custom logic happening
  upong JSON serialization and deserialization, and also for different
  libraries like `orjson`, to handle JSON serialization and deserialization

## [1.0.8] - 2021-06-19 :droplet:
- Corrects a bug forcing `camelCase` on examples objects handled as dataclasses
  (issue [#173](https://github.com/Neoteroi/BlackSheep/issues/173)), updating
  the dependency on `essentials-openapi` to [v1.0.4](https://github.com/Neoteroi/essentials-openapi/blob/v0.1.4/CHANGELOG.md#014---2021-06-19-droplet)
- Corrects a bug causing duplicate components definitions in generated OpenAPI
  documentation, when handling `T | None`
- Minor corrections to the `TestClient` class: HTTP HEAD, OPTIONS, and TRACE
  should not allow request content body, therefore the corresponding methods
  are updated to not support a `content` parameter
- Automatically generates `404` response documentation when a request handler
  defines an `T | None` return type (this happens only when the user doesn't
  specify the documentation for an endpoint)

## [1.0.7] - 2021-06-11 🍉
- Adds a `TestClient` class that simplifies testing of applications
- Fixes bug [#156](https://github.com/Neoteroi/BlackSheep/issues/156),
  preventing route parameters to work when the user doesn't follow Python
  naming conventions
- Adds support for automatic generation of OpenAPI Documentation for `Generic`
  types
- Improves the generation of OpenAPI Documentation for `pydantic` types and to
  support more object types (fixes [#167](https://github.com/Neoteroi/BlackSheep/issues/167))
- Ensures that request body is parsed as JSON only if the content type contains
  the "json" substring

## [1.0.6] - 2021-05-30 :birthday:
- Fixes bug [#153](https://github.com/Neoteroi/BlackSheep/issues/153),
  reintroducing compatibility with [Hypercorn](https://pgjones.gitlab.io/hypercorn/index.html)
- Fixes a bug that made links generated for the discovery of static files not
  working (double leading "/" in `href`)
- Provides a way to normalize request handlers' response type when using custom
  decorators (issue #135)
- Adds support for testing Hypercorn and tests Hypercorn in GitHub Actions

## [1.0.5] - 2021-05-11 :crown:
- Corrects details for documenting docstring parameters; i.e. supports
  documenting `request_body` in the same way a s `parameters`, and properly
  ignoring parameters handled by dependency injection and other kinds of bound
  values that should not appera in OpenAPI Documentation.

## [1.0.4] - 2021-05-09 :crown:
- Adds the `Application.exception_handler` decorator which registers exception
  handler functions
- Adds support for documenting parameters' descriptions, with support for
  various `docstring` formats: `Epytext`, `reStructuredText`, `Google`,
  `Numpydoc` (fixes #124, see discussion
  [#123](https://github.com/Neoteroi/BlackSheep/discussions/123))
- Corrects stubs for cookies: `Response.unset_cookie`, and `Cookie` same site
  annotation
- Updates `essentials-openapi` dependency to its next minor version, thus
  upgrading `PyYAML` dependency to `5.4.1`
- Updates `httptools` dependency to version `0.2.0`
- Throws exception for cookies whose value exceeds the standard length (#96)

## [1.0.3] - 2021-04-24 :cookie:
- Adds support for Python 3.10 and PEP 563 (however, it works with `httptools`
  built from its current default branch, because the version of `httptools`
  currently in `PyPi` does not support Python 3.10)
- Fixes bug [#109](https://github.com/Neoteroi/BlackSheep/issues/109) (client
  not handling properly various formats for Cookie time representations)
- Improves a detail in the client session URL handling (doesn't cause exception
  for an empty string URL, defaults to "/")

## [1.0.2] - 2021-04-15 :rocket:
- Applies normalization to return types, when a request handler doesn't return
  an instance of `Response` class, defaulting to a `Response` with JSON body
  in most cases, and plain/text if the request handler returns a string;
  this enables more accurate _automatic_ generation of OpenAPI Documentation
  (see #100)
- Renames `HtmlContent`, `JsonContent`, `FromJson`, and `JsonBinder` classes to
  respect Python naming conventions (to `HTMLContent`, `JSONContent`,
  `FromJSON`, and `JSONBinder`); however, the previous names are kept as
  aliases, for backward compatibility
- Corrects a detail in the `JSONContent` class default dumps function
- Adds support for logging the route pattern for each web request (for logging
  purposes, see issue [#99](https://github.com/Neoteroi/BlackSheep/issues/99))
- Adds support for OpenAPI Docs anonymous access, when a default authentication
  policy requires an authenticated user
- Adds support for [`ReDoc`](https://github.com/Redocly/redoc) UI (see [the
  documentation](https://www.neoteroi.dev/blacksheep/openapi/))

## [1.0.1] - 2021-03-20 :cake:
- Adds a built-in implementation for [sessions](https://www.neoteroi.dev/blacksheep/sessions/)
- Corrects a bug in cookie handling (#37!)
- Fixes #90, i.e. missing CORS response headers when exception are used to
  control the request handler's flow
- Corrects URLs in the README to point to [Neoteroi](https://github.com/Neoteroi),
  also for [Codecov](https://app.codecov.io/gh/Neoteroi/BlackSheep)

## [1.0.0] - 2021-02-25 :hatching_chick:
- Upgrades dependencies
- Improves the internal server error page and the code handling it
- Marks the web framework as stable

## [0.3.2] - 2021-01-24 :grapes:
- Logs handled and unhandled exceptions (fixes: #75)
- Adds support for [Flask Variable Rules syntax](https://flask.palletsprojects.com/en/1.1.x/quickstart/?highlight=routing#variable-rules) (ref. #76) and more granular control on the
  route parameters' patterns when matching web requests
- Adds the missing `html` method to the `Controller` class (#77) - thanks to
  [skivis](https://github.com/Neoteroi/BlackSheep/commits?author=skivis)!
- Deprecates the `ServeFilesOptions` class and reduces verbosity of the
  `Application.serve_files` method (#71)

## [0.3.1] - 2020-12-27 🎄
- Implements an abstraction layer to [handle CORS](https://www.neoteroi.dev/blacksheep/cors/)
- Improves the code API to handle [response cookies](https://www.neoteroi.dev/blacksheep/responses/#setting-cookies)
- Improves the default handling of authorization for request handlers (#69)
- Adds more binders: `FromText`, `FromBytes`, `RequestMethod`, `RequestURL`
- Improves `FromJSON` binder to support returning the dictionary after JSON deserialization
- Improves the default bad request response for invalid dataclass
- Adds two more features to the OpenAPI Documentation:
- - support defining common responses to be shared across all operations
- - support defining servers settings without subclassing `OpenAPIHandler`
- Fixes bugs: #54, #55, #68
- Renames `HttpException` class to `HTTPException` to follow [PEP 8](https://www.python.org/dev/peps/pep-0008/)

## [0.3.0] - 2020-12-16 :gear:
- Builds `wheels` and packs them in the distribution package

## [0.2.9] - 2020-12-12 🏳️
- Corrects inconsistent dependency causing an error in `pip-20.3.1`

## [0.2.8] - 2020-12-10 📜
- Links to the new website with documentation: [https://www.neoteroi.dev/blacksheep/](https://www.neoteroi.dev/blacksheep/)
- Removes links to the GitHub Wiki

## [0.2.7] - 2020-11-28 :octocat:
- Completely migrates to GitHub Workflows
- Corrects a bug in `view` method, preventing the word "name" from being a valid
  model property name
- Improves the `view` method to support built-in dataclasses, Pydantic models,
  and instances of user defined classes using `__dict__`
- Corrects bug in binding of services by name

## [0.2.6] - 2020-10-31 🎃

- Adds support for routes defined using mustaches (not only colon notation)
- Corrects two bugs happening when using `blacksheep` in Windows
- Improves the test suite to be compatible with Windows
- Adds a job running in Windows to the build and validation pipeline
- Adds `after_start` application event, fired when startup has been completed
- Adds `FromCookie` binder
- Adds automatic generation of **OpenAPI Documentation** and serving of
  Swagger UI, supporting [OpenAPI version 3](https://swagger.io/specification/) ✨
- Removes weird handling of DI `Services` and `Container` objects in the
  application
- Adds support for list of items to `BodyBinder`
- Adds `python-dateutil` dependency, and support for `datetime` and `date` to
  binders (i.e. possibility to have these automatically parsed and injected to
  request handlers' calls)
- Raises exception for a `typing.ForwardRef` during handlers normalization

## [0.2.5] - 2020-09-19 💯

- **100% test coverage**, with more than _1000_ tests
- Adds `py.types` file to the distribution package, related to
  [PEP484 stubs files](https://www.python.org/dev/peps/pep-0484/) (.pyi)
- Improves type annotations and work experience with **MyPy** and **Pylance**
- Adds support for specifying route paths when serving static files
- Adds support for serving static files from multiple folders
- Features to serve SPAs that use HTML5 History API for client side routing
- Corrects default headers feature
- Removes the rudimentary and obsolete sync logging middlewares
- Makes Jinja2 a required dependency and removes boilerplate used to make it
  optional
- Corrects default JSON dumps to handle dataclasses in `responses`

## [0.2.4] - 2020-09-08 💎

- Refactors the implementation of `binders` to be always type compliant (breaking change)
- Corrects handling of default parameters for binders
- Handles `UUID` bound parameters to request handlers
- Adds more tests for binders
- Sorts route handlers at application start
- Improves `pyi` and type annotations using recommendations from [Pylance](https://marketplace.visualstudio.com/items?itemName=ms-python.vscode-pylance)
- Upgrades to `httptools 0.1.*` to match the version used in recent versions of `uvicorn`

## [0.2.3] - 2020-08-22 🐌

- Adds a changelog
- Adds a code of conduct
- Replaces [`aiofiles`](https://github.com/Tinche/aiofiles) with dedicated file handling
- Improves code quality
- Improves code for integration tests
- Fixes bug [#37](https://github.com/Neoteroi/BlackSheep/issues/37)
