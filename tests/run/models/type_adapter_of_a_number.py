from pydantic import TypeAdapter

COUNT = TypeAdapter(int)
RATE = TypeAdapter(float)
PAIR = TypeAdapter(tuple[int, bool])


def main() -> None:
    print(COUNT.dump_json(3), RATE.dump_json(1.5), PAIR.dump_json((1, True)), COUNT.dump_python(4))


if __name__ == "__main__":
    main()
