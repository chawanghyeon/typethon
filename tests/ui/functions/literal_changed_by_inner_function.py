from typing import Literal

Mode = Literal["idle", "busy", "done"]


def in_loop() -> None:
    mode: Mode = "idle"
    steps = 0

    def step() -> None:
        nonlocal mode, steps
        steps += 1
        mode = "done" if steps > 1 else "busy"

    if mode != "done":
        for n in range(4):
            match mode:
                case "idle":
                    print("idle", n)
                case "busy":
                    print("busy", n)
            step()


def in_test() -> None:
    mode: Mode = "idle"

    def finish() -> bool:
        nonlocal mode
        mode = "done"
        return True

    if mode != "done" and finish():
        match mode:
            case "idle":
                print("idle")
            case "busy":
                print("busy")


def main() -> None:
    in_loop()
    in_test()


if __name__ == "__main__":
    main()
