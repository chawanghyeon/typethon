import io
import xml.etree.ElementTree as ET

from typethon import borrow


class Table:
    def __init__(self, rows: list[list[int]]) -> None:
        self.rows: list[list[int]] = [list(row) for row in rows]

    def first(self) -> borrow[list[int]]:
        return self.rows[0]


def main() -> None:
    kept = Table([[1], [2]]).first()
    print(kept)
    with io.BytesIO(b"<r><i k='1'/></r>") as f:
        root = ET.parse(f).getroot()
    for item in root:
        print(item.attrib)


if __name__ == "__main__":
    main()
