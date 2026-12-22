from uuid import NAMESPACE_DNS, NAMESPACE_URL, UUID, uuid4, uuid5


def main() -> None:
    u = UUID("12345678-1234-5678-1234-567812345678")
    print(u, repr(u), u.hex, str(u))
    print(UUID("12345678123456781234567812345678") == u, UUID("{12345678-1234-5678-1234-567812345678}") == u)
    print(UUID("urn:uuid:12345678-1234-5678-1234-567812345678") == u, UUID("ABCDEF00-1234-5678-1234-567812345678"))
    print(u < UUID("12345678-1234-5678-1234-567812345679"), u != UUID("00000000-0000-0000-0000-000000000000"))
    print(uuid5(NAMESPACE_DNS, "python.org"), uuid5(NAMESPACE_URL, "https://python.org/"))
    print(uuid5(uuid5(NAMESPACE_DNS, "a"), "b"))
    r = uuid4()
    print(len(str(r)), len(r.hex), r == r, r != uuid4(), str(r)[14], str(r)[19] in "89ab")
    ids = {u: "x", UUID("00000000-0000-0000-0000-000000000001"): "y"}
    print(ids[UUID("12345678-1234-5678-1234-567812345678")], len(ids), u == UUID(u.hex))
    print(sorted([UUID("00000000-0000-0000-0000-00000000000b"), UUID("00000000-0000-0000-0000-00000000000a")]))
    try:
        UUID("not a uuid")
    except ValueError as err:
        print(err)
    try:
        UUID("12345678-1234-5678-1234-56781234567")
    except ValueError as err:
        print(err)
    print(f"{u}", f"{u!r}", [u], (u, 1))


if __name__ == "__main__":
    main()
