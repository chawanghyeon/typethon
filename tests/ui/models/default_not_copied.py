from pydantic import BaseModel, ConfigDict, PrivateAttr


class Door:
    def __init__(self, name: str) -> None:
        self.name = name

    def __del__(self) -> None:
        print("closed", self.name)


def opened(name: str) -> Door:
    return Door(name)


class Room(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    size: int
    door: Door = opened("front")
    _back: Door = PrivateAttr(default=opened("back"))


def main() -> None:
    room = Room(size=3)
    print(room.size, room.door.name)


if __name__ == "__main__":
    main()
