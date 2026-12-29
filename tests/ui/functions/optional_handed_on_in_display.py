def get(path, params=None):
    return path + str(params or {})


def page(path, body):
    return path + str(body)


def items(limit=None, name=None):
    print(page("/x", {"limit": limit, "n": 3}))
    print(page("/y", [name]))
    return get("/items", {"limit": limit})


def main():
    print(items(), items(3, "k"))


if __name__ == "__main__":
    main()
