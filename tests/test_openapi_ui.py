from blacksheep.server.openapi.ui import (
    REDOC_UI_JS_URL,
    ReDocUIProvider,
    UIFilesOptions,
    UIOptions,
    UIProvider,
)


def test_redoc_ui_js_module_loads_custom_js_url_as_module():
    provider = ReDocUIProvider(
        ui_files=UIFilesOptions(js_url="/static/redoc.js"), js_module=True
    )

    html = provider.get_openapi_ui_html(UIOptions("openapi.json", "Example API"))

    assert '<script type="module" src="/static/redoc.js"></script>' in html


def test_redoc_ui_files_assigned_after_init_are_loaded_as_classic_script():
    provider = ReDocUIProvider()
    provider.ui_files = UIFilesOptions(js_url="/static/redoc.js")

    html = provider.get_openapi_ui_html(UIOptions("openapi.json", "Example API"))

    assert '<script src="/static/redoc.js"></script>' in html


def test_redoc_ui_subclass_that_skips_redoc_init_loads_default_files_as_module():
    class CustomReDocUIProvider(ReDocUIProvider):
        def __init__(self) -> None:
            UIProvider.__init__(self, "/redocs")

    provider = CustomReDocUIProvider()

    html = provider.get_openapi_ui_html(UIOptions("openapi.json", "Example API"))

    assert f'<script type="module" src="{REDOC_UI_JS_URL}"></script>' in html
