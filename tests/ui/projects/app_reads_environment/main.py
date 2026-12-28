import os
import sys

import uvicorn


def main() -> None:
    if len(sys.argv) > 1:
        os.environ["SHOP_DB"] = sys.argv[1]
    uvicorn.run("shop.api:app", host="127.0.0.1", port=8000)


if __name__ == "__main__":
    main()
