from urllib.parse import urlsplit


def main() -> None:
    for url in ("http://a\uff0fb/c", "http://it's\uff0fb/c", 'http://"a"\u2100/c', "http://a\\b\uff20c/d"):
        try:
            print(urlsplit(url).netloc)
        except ValueError as e:
            print(e)


if __name__ == "__main__":
    main()
