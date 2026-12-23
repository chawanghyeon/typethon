import argparse


def main() -> None:
    parser = argparse.ArgumentParser(prog="demo")
    parser.add_argument("--mode", default="a")
    args = parser.parse_args(["--mode", "c"])
    if args.mode == "a":
        size = 1
    elif args.mode == "c":
        size = 3
    else:
        parser.error("unknown mode " + args.mode)
    print(size)
    limit = 1 if size > 3 else None
    try:
        if limit is None:
            parser.error("no limit")
        print(limit + 1)
    except SystemExit as e:
        print("exit", e)
    for step in range(3):
        try:
            if step == 0:
                parser.exit()
            elif step == 1:
                parser.exit(3, "stopped\n")
            else:
                parser.exit(message="done\n", status=5)
        except SystemExit as e:
            print("exit", e)


if __name__ == "__main__":
    main()
