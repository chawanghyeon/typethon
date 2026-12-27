from datetime import datetime, time

TEXTS = (
    "23:59.5",
    "2359.5",
    "23.5",
    "23:59,5",
    "23:59:59.5",
    "235959,25",
    "23:59:59+01.5",
    "23:59:59+01:00.5",
    "23:59:59+0100,5",
    "23:59:59+010000.5",
    "23:59:59+01:00:00.5",
    "23:59:59-23:59:59.999999",
    "23:59:59+99:99.9",
)


def main() -> None:
    for text in TEXTS:
        try:
            print(text, repr(time.fromisoformat(text)))
        except ValueError as e:
            print(text, e)
        try:
            print(text, repr(datetime.fromisoformat("2024-02-29T" + text)))
        except ValueError as e:
            print(text, e)


if __name__ == "__main__":
    main()
