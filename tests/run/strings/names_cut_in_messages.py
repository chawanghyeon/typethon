import shutil
from typing import Any


class 아주긴이름을가진예외이고글자가많아서메시지를자르면글자가운데가잘린다하나둘셋넷(Exception):
    pass


def main() -> None:
    long = "/" + "가" * 2000
    try:
        shutil.copyfile(long, "x")
    except OSError as e:
        print(e.filename == long, str(e)[-2:], len(str(e)) > 2000)
    x: Any = {"a": 1}
    try:
        print(x["가" * 100])
    except KeyError as e:
        print(len(str(e)))
    try:
        raise 아주긴이름을가진예외이고글자가많아서메시지를자르면글자가운데가잘린다하나둘셋넷("가")
    except 아주긴이름을가진예외이고글자가많아서메시지를자르면글자가운데가잘린다하나둘셋넷 as e:
        print(type(e).__name__[::-1], e)


if __name__ == "__main__":
    main()
