from collections.abc import Generator

import httpx


class Signed(httpx.Auth):
    def auth_flow(self, request: httpx.Request) -> Generator[httpx.Request, httpx.Response, None]:
        request.headers["X-Token"] = "t"
        yield request


def main() -> None:
    print(httpx.get("http://localhost/", auth=Signed()).status_code)


if __name__ == "__main__":
    main()
