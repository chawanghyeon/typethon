from typing import Literal

from pydantic import TypeAdapter

Names = TypeAdapter(list[str])
Sides = TypeAdapter(list[Literal["x", "y"]])


def main() -> None:
    print(Names.validate_json('["z"]'))
    try:
        print(Sides.validate_json('["z"]'))
    except ValueError as e:
        print(str(e).splitlines()[0])


if __name__ == "__main__":
    main()
