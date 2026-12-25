import urllib.request
from http.client import HTTPMessage, HTTPResponse


class Quiet(urllib.request.HTTPRedirectHandler):
    def http_error_302(
        self, req: urllib.request.Request, fp: HTTPResponse, code: int, msg: str, headers: HTTPMessage
    ) -> HTTPResponse:
        return fp


class Logged(urllib.request.BaseHandler):
    def http_request(self, req: urllib.request.Request) -> None:
        print(req.full_url)


def main() -> None:
    print(urllib.request.build_opener(Quiet, Logged()).open("http://127.0.0.1:9/").status)


if __name__ == "__main__":
    main()
