import json
from dataclasses import dataclass, field

FAVICON = "https://fastapi.tiangolo.com/img/favicon.png"
SWAGGER_JS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui-bundle.js"
SWAGGER_CSS = "https://cdn.jsdelivr.net/npm/swagger-ui-dist@5/swagger-ui.css"
REDOC_JS = "https://cdn.jsdelivr.net/npm/redoc@2/bundles/redoc.standalone.js"
FONTS = "https://fonts.googleapis.com/css?family=Montserrat:300,400,700|Roboto:300,400,700"
SWAGGER_PARAMETERS: dict[str, object] = {
    "dom_id": "#swagger-ui",
    "layout": "BaseLayout",
    "deepLinking": True,
    "showExtensions": True,
    "showCommonExtensions": True,
}
REDIRECT_SCRIPT = """<!doctype html>
<html lang="en-US">
<head>
    <title>Swagger UI: OAuth2 Redirect</title>
</head>
<body>
<script>
    'use strict';
    function run () {
        var oauth2 = window.opener.swaggerUIRedirectOauth2;
        var sentState = oauth2.state;
        var redirectUrl = oauth2.redirectUrl;
        var isValid, qp, arr;

        if (/code|token|error/.test(window.location.hash)) {
            qp = window.location.hash.substring(1).replace('?', '&');
        } else {
            qp = location.search.substring(1);
        }

        arr = qp.split("&");
        arr.forEach(function (v,i,_arr) { _arr[i] = '"' + v.replace('=', '":"') + '"';});
        qp = qp ? JSON.parse('{' + arr.join() + '}',
                function (key, value) {
                    return key === "" ? value : decodeURIComponent(value);
                }
        ) : {};

        isValid = qp.state === sentState;

        if ((
          oauth2.auth.schema.get("flow") === "accessCode" ||
          oauth2.auth.schema.get("flow") === "authorizationCode" ||
          oauth2.auth.schema.get("flow") === "authorization_code"
        ) && !oauth2.auth.code) {
            if (!isValid) {
                oauth2.errCb({
                    authId: oauth2.auth.name,
                    source: "auth",
                    level: "warning",
                    message: "Authorization may be unsafe, passed state was changed in server. The passed state wasn't returned from auth server."
                });
            }

            if (qp.code) {
                delete oauth2.state;
                oauth2.auth.code = qp.code;
                oauth2.callback({auth: oauth2.auth, redirectUrl: redirectUrl});
            } else {
                let oauthErrorMsg;
                if (qp.error) {
                    oauthErrorMsg = "["+qp.error+"]: " +
                        (qp.error_description ? qp.error_description+ ". " : "no accessCode received from the server. ") +
                        (qp.error_uri ? "More info: "+qp.error_uri : "");
                }

                oauth2.errCb({
                    authId: oauth2.auth.name,
                    source: "auth",
                    level: "error",
                    message: oauthErrorMsg || "[Authorization failed]: no accessCode received from the server."
                });
            }
        } else {
            oauth2.callback({auth: oauth2.auth, token: qp, isValid: isValid, redirectUrl: redirectUrl});
        }
        window.close();
    }

    if (document.readyState !== 'loading') {
        run();
    } else {
        document.addEventListener('DOMContentLoaded', function () {
            run();
        });
    }
</script>
</body>
</html>
"""  # noqa: E501


def html_safe_json(value: object) -> str:
    return json.dumps(value).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def indented(lines: list[str]) -> str:
    return "".join(f"    {line}\n" for line in lines)


@dataclass
class SwaggerPage:
    openapi_url: str
    title: str
    css: str = SWAGGER_CSS
    js: str = SWAGGER_JS
    favicon: str = FAVICON
    oauth2_redirect: str | None = None
    init_oauth: dict[str, object] | None = None
    parameters: dict[str, object] = field(default_factory=dict)


def swagger_page(page: SwaggerPage) -> str:
    head = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        '<meta name="viewport" content="width=device-width, initial-scale=1.0">',
        f'<link type="text/css" rel="stylesheet" href="{page.css}">',
        f'<link rel="shortcut icon" href="{page.favicon}">',
        f"<title>{page.title}</title>",
        "</head>",
        "<body>",
        '<div id="swagger-ui">',
        "</div>",
        f'<script src="{page.js}"></script>',
        "<!-- `SwaggerUIBundle` is now available on the page -->",
        "<script>",
        "const ui = SwaggerUIBundle({",
        f"    url: '{page.openapi_url}',",
    ]
    shown = {**SWAGGER_PARAMETERS, **page.parameters}
    options = "".join(f"{html_safe_json(k)}: {html_safe_json(v)},\n" for k, v in shown.items())
    redirect = f"oauth2RedirectUrl: window.location.origin + '{page.oauth2_redirect}'," if page.oauth2_redirect else ""
    tail = [
        "presets: [",
        "    SwaggerUIBundle.presets.apis,",
        "    SwaggerUIBundle.SwaggerUIStandalonePreset",
        "    ],",
        "})",
    ]
    closing = ["</script>", "</body>", "</html>"]
    middle = "\n    ".join(["", *tail])
    oauth = f"\n        ui.initOAuth({html_safe_json(page.init_oauth)})\n        " if page.init_oauth else ""
    return "\n" + indented(head) + "    " + options + redirect + middle + oauth + "\n" + indented(closing) + "    "


@dataclass
class RedocPage:
    openapi_url: str
    title: str
    js: str = REDOC_JS
    favicon: str = FAVICON
    fonts: bool = True


def redoc_html(page: RedocPage) -> str:
    head = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        f"<title>{page.title}</title>",
        "<!-- needed for adaptive design -->",
        '<meta charset="utf-8"/>',
        '<meta name="viewport" content="width=device-width, initial-scale=1">',
    ]
    fonts = f'\n    <link href="{FONTS}" rel="stylesheet">\n    ' if page.fonts else ""
    body = [
        f'<link rel="shortcut icon" href="{page.favicon}">',
        "<!--",
        "ReDoc doesn't change outer page styles",
        "-->",
        "<style>",
        "  body {",
        "    margin: 0;",
        "    padding: 0;",
        "  }",
        "</style>",
        "</head>",
        "<body>",
        "<noscript>",
        "    ReDoc requires Javascript to function. Please enable it to browse the documentation.",
        "</noscript>",
        f'<redoc spec-url="{page.openapi_url}"></redoc>',
        f'<script src="{page.js}"> </script>',
        "</body>",
        "</html>",
    ]
    return "\n" + indented(head) + "    " + fonts + "\n" + indented(body) + "    "


def oauth2_redirect_page() -> str:
    lines = REDIRECT_SCRIPT.splitlines()
    return "\n" + "".join(f"    {line}\n" if line else "\n" for line in lines) + "        "
