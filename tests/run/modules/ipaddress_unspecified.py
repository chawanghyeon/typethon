import ipaddress


def main() -> None:
    for text in ("0.0.0.0", "0.0.0.0/0", "0.0.0.0/32", "0.0.0.0/8", "0.0.0.1/8"):
        found = ipaddress.IPv4Interface(text)
        print(found, found.is_unspecified, found.ip.is_unspecified, found.network.is_unspecified)
    for text in ("::/128", "::/64", "::1/128"):
        wide = ipaddress.IPv6Interface(text)
        print(wide, wide.is_unspecified, wide.ip.is_unspecified, wide.network.is_unspecified)
    print(ipaddress.IPv4Address("0.0.0.0").is_unspecified, ipaddress.IPv4Address("0.0.0.1").is_unspecified)


if __name__ == "__main__":
    main()
