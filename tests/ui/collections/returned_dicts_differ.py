def saved(name: str):
    if not name:
        return {"error": "no name"}
    return {"success": True}


def main() -> None:
    print(saved("a"), saved(""))


if __name__ == "__main__":
    main()
