from collections import ChainMap


def given(mode: str) -> dict[str, str]:
    return {"mode": mode, "port": "8080"}


def main() -> None:
    defaults: ChainMap[str, str] = ChainMap({"host": "localhost", "port": "80", "mode": "slow"})
    settings = defaults.new_child(given("fast"))
    final = settings.new_child({"mode": "debug"})
    print(final["host"], final["port"], final["mode"], len(final.maps))
    print(sorted(final.items()), final.maps[1]["mode"])
    override = {"host": "example.org"}
    last = final.new_child(m=override)
    last["mode"] = "last"
    print(last, last["mode"], last["host"])
    empty = last.new_child(None)
    empty["port"] = "1"
    print(empty.maps[0], empty.maps[1], len(empty.maps))
    print(len(empty.new_child().maps))


if __name__ == "__main__":
    main()
