import json
from json import JSONDecodeError, JSONDecoder

TEXTS = ("\ufeff{}", "\ufeff", " \ufeff{}", "[\ufeff]", '"\ufeff"')


def main() -> None:
    decoder = JSONDecoder()
    for text in TEXTS:
        try:
            print(ascii(text), len(json.loads(text)))
        except JSONDecodeError as e:
            print(ascii(text), e.msg, e.pos, e)
        try:
            print(len(decoder.decode(text)))
        except JSONDecodeError as e:
            print(e)
    print(json.loads("\ufeff[1]".encode()))


if __name__ == "__main__":
    main()
