from dataclasses import dataclass
from typing import Protocol

from typethon import inout


class Named(Protocol):
    name: str


class Drawable(Protocol):
    def draw(self) -> str: ...


class Sprite(Named, Drawable, Protocol):
    layer: int


class Base:
    def __init__(self, name: str) -> None:
        self.name: str = name

    def draw(self) -> str:
        return "base " + self.name


class Hero(Base):
    def __init__(self, name: str, layer: int) -> None:
        super().__init__(name)
        self.layer: int = layer

    def draw(self) -> str:
        return f"hero {self.name} on {self.layer}"


@dataclass
class Tile:
    layer: int
    cost: float
    name: str

    def draw(self) -> str:
        return f"tile {self.name} at {self.cost}"


def rename(items: inout[list[Named]]) -> None:
    for i in range(len(items)):
        items[i].name = items[i].name.upper()


def drawn(items: list[Drawable]) -> list[str]:
    return [item.draw() for item in items]


def main() -> None:
    sprites: list[Sprite] = [Hero("ann", 2), Tile(1, 0.5, "grass")]
    print([s.layer for s in sprites], [s.name for s in sprites], [s.draw() for s in sprites])
    sprites[0].layer = 9
    sprites[1].layer += 4
    print([s.layer for s in sprites], sprites[0].draw())
    drawables: list[Drawable] = [Base("b"), Hero("h", 0), Tile(5, 1.5, "sand")]
    print(drawn(drawables))
    bases: list[Base] = [Base("x"), Hero("y", 7)]
    print([b.draw() for b in bases])
    drawables.append(bases.pop())
    drawables.append(bases.pop())
    print(drawn(drawables))
    names: list[Named] = [Base("first"), Tile(0, 0.0, "second")]
    names.append(sprites.pop())
    names.append(sprites.pop())
    rename(names)
    print([n.name for n in names], len(sprites))
    try:
        bases.pop()
    except IndexError as e:
        print("IndexError", e)


if __name__ == "__main__":
    main()
