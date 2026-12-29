class App:
    def __init__(self, port: int) -> None:
        self.port: int = port
        self.log: list[str] = []


class Handler:
    def __init__(self, app: App) -> None:
        self.app: App = app

    def go(self) -> None:
        self.hit()

    def hit(self) -> None:
        self.app.log.append("hit")
        self.app.port += 1


def main() -> None:
    app = App(3)
    h = Handler(app)
    h.go()
    print(app.port, app.log)


if __name__ == "__main__":
    main()
