class Ref:
    def __init__(self, n: int) -> None:
        self.n: int = n


class Doc:
    def __init__(self) -> None:
        self.files: dict[str, dict[str, str]] | None = None
        self.table = {}

    @staticmethod
    def walk(root, nodes: list[Ref], filters: list[str]) -> None:
        for part in root.parts:
            nodes.append(part)

    def get_table(self):
        return self.table

    def get(self):
        if self.files:
            return self.files
        nodes = []
        self.files = {}
        Doc.walk(self, nodes, ["a"])
        self.get_table()
        for node in nodes:
            if node.n:
                if not str(node.n) in self.files:
                    self.files[str(node.n)] = {"ext": "", "content": ""}
                self.files[str(node.n)]["content"] = "!"
        return self.files


def main() -> None:
    doc = Doc()
    print(doc.get())


if __name__ == "__main__":
    main()
