import argparse


class Client:
    NAMES = "ab"

    @classmethod
    def params(cls, args) -> str:
        return cls.NAMES[args.index]

    def run(self, args: argparse.Namespace) -> str:
        return self.params(args)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--index", type=int, default=1)
    print(Client().run(parser.parse_args()))


if __name__ == "__main__":
    main()
