def doubled(x: float) -> float:
    return x * 2


def shout(text: str) -> str:
    return text.upper()


models = {}
hooks = []
last = None


def load() -> None:
    global models, hooks, last
    models["double"] = doubled
    hooks.append(shout)
    last = shout


def main() -> None:
    global models
    load()
    print(models["double"](2.5))
    for hook in hooks:
        print(hook("a"))
    if last is not None:
        print(last("b"))
    models.clear()
    print(len(models))


if __name__ == "__main__":
    main()
