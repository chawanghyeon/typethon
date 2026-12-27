from common import sqrt as square_root
from compat import dataclass, json, whole
from middle import *  # noqa: F403


@dataclass
class Item:
    size: int


def main() -> None:
    print(json.dumps({"a": [1, 2]}), whole(2.5), Item(3))
    print(square_root(9.0), ceil(2.1), root(4.0), LIMIT, STEP, os.path.basename("a/b"))  # noqa: F405


if __name__ == "__main__":
    main()
