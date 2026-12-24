def main() -> None:
    try:
        raise ExceptionGroup("m", [ValueError("v")])
    except ExceptionGroup as eg:
        print(eg.args)


if __name__ == "__main__":
    main()
