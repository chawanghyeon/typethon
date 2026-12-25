import ssl
import urllib.request
from email.message import Message
from http.client import HTTPMessage, HTTPResponse
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, OpenerDirector, ProxyHandler, Request, build_opener


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(  # type: ignore  # noqa: PLR0913
        self, req: Request, fp: HTTPResponse, code: int, msg: str, headers: Message, newurl: str
    ) -> Request | None:
        return None


class Api:
    def __init__(self, secure: bool) -> None:
        self.opener: OpenerDirector = build_opener(NoRedirect(), ProxyHandler({}))
        self.context: ssl.SSLContext | None = None if secure else ssl._create_unverified_context()

    def fetch(self, url: str) -> str:
        try:
            with self.opener.open(Request(url, headers={"X-Key": "k"}), timeout=1) as answer:
                return str(answer.status)
        except URLError as error:
            return f"{type(error).__name__} {error.reason}"

    def checked(self, url: str) -> str:
        try:
            with urllib.request.urlopen(url, context=self.context) as answer:
                return str(answer.status)
        except URLError as error:
            return f"{type(error).__name__} {error.reason}"


def request_members() -> None:
    request = Request("http://user@Example.com:81/a/b?q=1#part", data=b"x", headers={"content-type": "text/plain"})
    print(request.type, request.host, request.selector, request.fragment, request.origin_req_host)  # type: ignore
    print(request.unverifiable, request.get_method(), request.full_url)
    request.add_unredirected_header("X-ONCE", "1")
    print(request.has_header("X-once"), request.get_header("X-once"), request.get_header("X-no", "none"))
    print(sorted(request.header_items()))
    request.remove_header("Content-type")
    print(request.header_items(), Request("https://a.b?x=1").selector, Request("https://a.b").host)


def errors() -> None:
    error = HTTPError("http://a.b/c", 404, "Not Found", HTTPMessage(), None)
    print(repr(error), error, error.code, error.status, error.url, error.geturl(), error.reason)
    try:
        raise error
    except HTTPError as caught:
        with caught:
            print(caught.code, caught.msg)


def main() -> None:
    request_members()
    errors()
    for secure in [True, False]:
        api = Api(secure)
        print(api.fetch("gopher://a/b"), api.checked("gopher://a/b"))
        print(api.context is None or (api.context.verify_mode == ssl.CERT_NONE and not api.context.check_hostname))


if __name__ == "__main__":
    main()
