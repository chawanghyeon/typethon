def main() -> None:
    try:
        raise ExceptionGroup("m")
    except ExceptionGroup as eg:
        print(eg)


if __name__ == "__main__":
    main()
