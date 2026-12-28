from typing import ClassVar


class Plugin:
    made: ClassVar[int] = 0

    def note(self) -> int:
        Plugin.made += 1
        return Plugin.made


class Loader(Plugin):
    def mark(self) -> int:
        Loader.made += 10
        return Loader.made

    @classmethod
    def reset(cls) -> None:
        cls.made = 0


class Saver(Plugin):
    made: ClassVar[int] = 5

    def mark(self) -> int:
        Saver.made += 10
        return Saver.made


def main() -> None:
    p, q = Plugin(), Loader()
    print(p.note(), q.note(), Loader.made, q.mark(), Saver().mark())
    Loader.reset()


if __name__ == "__main__":
    main()
