import uuid

SPACE = uuid.NAMESPACE_DNS


def named(space: uuid.UUID, name: str) -> str:
    return str(uuid.uuid5(space, name))


def main() -> None:
    print(SPACE == uuid.NAMESPACE_DNS, {uuid.NAMESPACE_OID: 1})
    base = uuid.NAMESPACE_URL
    print(base, base.hex)
    print(named(uuid.NAMESPACE_DNS, "caf\u00e9.org"))
    for space in (uuid.NAMESPACE_OID, uuid.NAMESPACE_X500):
        print(uuid.uuid5(space, "") == uuid.UUID(named(space, "")), space)


if __name__ == "__main__":
    main()
