from urllib.request import urlopen


def main() -> None:
    for url in ("http://localhost:1/é", "http://localhost:1/a?q=안녕"):
        try:
            urlopen(url, timeout=1)
        except UnicodeEncodeError as error:
            print("encode", error)
        except OSError as error:
            print("os", error)


if __name__ == "__main__":
    main()
