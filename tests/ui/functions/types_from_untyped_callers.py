import json


class Client:
    def __init__(self, base):
        self.base = base

    def fetch(self, path, retries=2):
        print(self.address(path, "v1"), retries)

    def address(self, path, version):
        return f"{self.base}/{version}/{path}"


def label(name, *parts):
    return name + ":" + ",".join(parts)


def report(rows, title):
    for row in rows:
        print(title, row["id"], row.get("name"))


def every(path):
    client = Client("http://localhost")
    lines = path.lower().split("/")
    for line in lines:
        client.fetch(line)
        print(label(line, "a", line))
    report(json.loads('[{"id": 1, "name": "a"}]'), lines[0])


def command(folder, count):
    print(["git", "-C", folder, "log"], f"{count:04d}")


if __name__ == "__main__":
    every("One/Two")
    command(".", 3)
