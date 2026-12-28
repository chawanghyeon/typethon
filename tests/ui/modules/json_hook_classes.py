import json
from collections import OrderedDict
from decimal import Decimal


def main() -> None:
    row = json.loads('{"b": 1.10, "a": 2}', parse_float=Decimal)
    print(row["a"], Decimal(str(row["b"])))
    table = json.loads('{"b": 1, "a": 2}', object_pairs_hook=OrderedDict)
    print(list(table))


if __name__ == "__main__":
    main()
