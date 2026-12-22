from uuid import UUID


def main() -> None:
    u = UUID("12345678-1234-5678-1234-567812345678")
    print(f"{u:>40}")


if __name__ == "__main__":
    main()
