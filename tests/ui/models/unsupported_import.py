from pydantic import BaseModel, FilePath


class Upload(BaseModel):
    path: FilePath


def main() -> None:
    print(repr(Upload(path="a.txt")))


if __name__ == "__main__":
    main()
