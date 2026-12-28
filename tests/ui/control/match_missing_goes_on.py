from enum import Enum


class Light(Enum):
    RED = "red"
    AMBER = "amber"
    GREEN = "green"


LAST: str = "none"


def act(light: Light) -> list[str]:
    done = ["look"]
    match light:
        case Light.RED:
            done.append("stop")
        case Light.GREEN:
            done.append("go")
    done.append(light.value)
    return done


def speed(light: Light) -> int:
    match light:
        case Light.RED:
            found = 0
        case Light.GREEN:
            found = 50
    return found


def word(light: Light) -> str | None:
    match light:
        case Light.GREEN:
            return "go"


def remember(light: Light) -> str:
    global LAST
    match light:
        case Light.RED:
            LAST = "red"
    return LAST


def main() -> None:
    for light in Light:
        match light:
            case Light.GREEN:
                print("may go")
        print(act(light))
    print(speed(Light.RED), speed(Light.GREEN), word(Light.RED), remember(Light.GREEN))


if __name__ == "__main__":
    main()
