import json

NOTES = {}


class Api:
    store = {}
    hits = 0

    def __init__(self, path):
        self.path = path

    def post(self, text):
        data = json.loads(text)
        self.store[data["id"]] = data
        NOTES[self.path] = data

    def show(self):
        Api.hits += 1
        print(self.store, NOTES, Api.hits)


def main():
    a = Api("/x")
    a.post('{"id": "a"}')
    a.show()


if __name__ == "__main__":
    main()
