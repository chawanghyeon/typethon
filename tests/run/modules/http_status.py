import http
from http import HTTPStatus
from http.client import HTTPException, responses


def check(status: int) -> None:
    if status >= HTTPStatus.BAD_REQUEST:
        raise HTTPException(f"bad {status}")


def main() -> None:
    s = HTTPStatus.NOT_FOUND
    print(s, repr(s), s.value, s.name, s.phrase, s.description, s == 404, s > 400)
    print(HTTPStatus(503).phrase, http.HTTPStatus.OK, f"{HTTPStatus.OK:d}", responses[418], responses.get(999, "?"))
    try:
        HTTPStatus(999)
    except ValueError as e:
        print(e)
    try:
        check(200)
        check(500)
    except HTTPException as e:
        print(type(e).__name__, e)
    print(len(HTTPStatus))


if __name__ == "__main__":
    main()
