from dataclasses import dataclass

K = 9


@dataclass
class A:
    y: int = K
    K: int = 1
    z: int = K

    def shifted(self, by: int = K) -> int:
        return self.z + by + K


def pick(K: int, b: int = K) -> int:
    return K + b


def main() -> None:
    print(A(), A().shifted(), pick(1))


if __name__ == "__main__":
    main()
