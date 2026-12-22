from pwdlib import PasswordHash


def main() -> None:
    hashers = [PasswordHash(()), PasswordHash([1, 2])]
    print(hashers[0].hash("pw"))


if __name__ == "__main__":
    main()
