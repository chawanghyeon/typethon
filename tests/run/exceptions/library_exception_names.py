import base64
import json
import re
from decimal import Decimal, InvalidOperation


def failed(kind: int, text: str) -> str:
    try:
        if kind == 0:
            re.compile(text)
        elif kind == 1:
            base64.b64decode(text)
        elif kind == 2:
            json.loads(text)
        else:
            Decimal(text)
    except (re.error, ValueError) as e:
        return f"{type(e).__name__} {e!r}"
    except InvalidOperation as e:
        return type(e).__name__
    return "read"


def main() -> None:
    for kind, text in enumerate(("(", "Y", "[", "x")):
        print(failed(kind, text))
    print(failed(0, "a+"))


if __name__ == "__main__":
    main()
