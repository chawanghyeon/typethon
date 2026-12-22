from pydantic import BaseModel, conint


class Cart(BaseModel):
    count: conint(strict=True, gt=0)  # type: ignore


def main() -> None:
    print(repr(Cart(count=1)))


if __name__ == "__main__":
    main()
