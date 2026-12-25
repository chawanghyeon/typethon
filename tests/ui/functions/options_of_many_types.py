class Hook:
    def __init__(self, url: str, **kwargs) -> None:
        self.url: str = url
        self.timeout = kwargs.get("timeout")
        self.wait = kwargs.get("wait", True)
        self.embeds = kwargs.get("embeds", [])


def scaled(**sizes) -> int:
    return sizes.get("a", 1) + sizes.get("b", 2)


def main() -> None:
    h = Hook("u", timeout=3.5, name="x")
    print(h.url, h.timeout, h.wait, h.embeds, scaled(a=4))


if __name__ == "__main__":
    main()
