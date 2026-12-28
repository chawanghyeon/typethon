import hmac


def main() -> None:
    print(hmac.new(b"key", b"text", "sha1").hexdigest())
    try:
        print(hmac.new(b"key", b"text").hexdigest())
    except TypeError as e:
        print("TypeError", e)
    try:
        print(hmac.new(b"key").hexdigest())
    except TypeError as e:
        print("TypeError", e)


if __name__ == "__main__":
    main()
