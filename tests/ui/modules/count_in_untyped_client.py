import itertools
import json


class Client:
    def __init__(self, name):
        self._ids = itertools.count(1)
        self.name = name

    def rpc(self, method, params):
        req_id = next(self._ids)
        return json.dumps({"id": req_id, "method": method, "params": params})

    def status(self):
        return self.rpc("status", {})


if __name__ == "__main__":
    c = Client("a")
    print(c.status(), c.rpc("x", {"a": 1}))
