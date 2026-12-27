from pydantic import BaseModel


class Codes(BaseModel):
    name: str
    held: set[int]


def main() -> None:
    codes = Codes(name="c", held={7, 15})
    shared, deep = codes.model_copy(), codes.model_copy(deep=True)
    print(shared == codes, deep == codes)
    print(list(shared.held) == list(codes.held), list(deep.held) == list(codes.held))


if __name__ == "__main__":
    main()
