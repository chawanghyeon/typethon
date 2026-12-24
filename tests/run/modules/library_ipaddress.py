import ipaddress
from ipaddress import AddressValueError, IPv4Address, IPv4Interface, IPv6Address, IPv6Interface, NetmaskValueError


def read_v4(text: str) -> str:
    try:
        return repr(IPv4Address(text))
    except AddressValueError as error:
        return f"{type(error).__name__}: {error}"


def read_v6(text: str) -> str:
    try:
        return repr(IPv6Address(text))
    except AddressValueError as error:
        return f"{type(error).__name__}: {error}"


def show_parsing() -> None:
    texts = ["1.2.3.4", "0.0.0.0", "255.255.255.255", "", "1.2.3", "1.2.3.256", "1.2.3.04", "1.2.3.", "1.2.3.x"]
    for text in [*texts, "1.2.3.1000", "1.2.3.4/8", " 1.2.3.4", "1.2.3.\u0664"]:
        print(repr(text), read_v4(text))
    sixes = ["::", "::1", "1::", "2001:db8::8:800:200c:417a", "2001:DB8:0:0:1:0:0:1", "::ffff:10.0.0.1"]
    bad = ["", ":", "1:2", "1:2:3:4:5:6:7", "1:2:3:4:5:6:7:8:9", "1::2::3", ":1:2:3:4:5:6:7", "1:2:3:4:5:6:7:"]
    odd = ["::g", "::12345", "64:ff9b::1.2.3.4", ":1::2", "1::2:", "1:2:3:4::5:6:7:8", "::1.2.3", "::1/64"]
    more = ["fe80::1%", "fe80::1%a%b", "1:0:0:2:3:0:0:4", "f" * 46, "0:" * 60, "1:2:3:4:5:6:7:8:9:a:b"]
    for text in [*sixes, *bad, *odd, *more]:
        print(repr(text), read_v6(text))


def show_numbers() -> None:
    print(IPv4Address(0), IPv4Address(3232235777), IPv6Address(1), IPv6Address(2**62))
    print(int(IPv4Address("192.168.1.1")), int(IPv6Address("::ffff")), IPv4Address("1.2.3.4").packed)
    print(IPv4Address(b"\x0a\x00\x00\x01"), IPv6Address(b"\x20\x01" + b"\x00" * 13 + b"\x05"))
    print(IPv6Address("2001:db8::1").packed)
    for number in (-1, 2**32):
        try:
            print(IPv4Address(number))
        except AddressValueError as error:
            print(error)
    try:
        print(IPv6Address(-5))
    except AddressValueError as error:
        print(error)
    try:
        print(IPv4Address(b"\x01\x02"))
    except AddressValueError as error:
        print(error)
    print(ipaddress.v4_int_to_packed(16909060), ipaddress.v6_int_to_packed(258))
    try:
        print(ipaddress.v4_int_to_packed(2**32))
    except ValueError as error:
        print(error)
    try:
        print(ipaddress.v6_int_to_packed(-1))
    except ValueError as error:
        print(error)
    print(ipaddress.IPV4LENGTH, ipaddress.IPV6LENGTH)


def show_arithmetic() -> None:
    four, six = IPv4Address("10.0.0.255"), IPv6Address("2001:db8::ffff:ffff")
    print(four + 1, four - 256, six + 1, six - 1, IPv6Address("1::") - 1)
    for step in (1, -4294967296):
        try:
            print(IPv4Address("255.255.255.255") + step)
        except AddressValueError as error:
            print(error)
    try:
        print(IPv6Address("ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff") + 2)
    except AddressValueError as error:
        print(error)
    print(four == IPv4Address("10.0.0.255"), four != four + 1, four < four + 1)
    print(four <= four, four > four, four >= four + 1)
    print(sorted([IPv4Address("10.0.0.2"), IPv4Address("9.255.0.1"), IPv4Address("10.0.0.1")]))
    seen = {four: "first", four + 1: "second"}
    print(seen[IPv4Address("10.0.1.0")], four in seen, IPv4Address("1.1.1.1") in seen, len({six, six + 0, six + 1}))


def flags_v4(address: IPv4Address) -> list[bool]:
    return [
        address.is_multicast,
        address.is_private,
        address.is_global,
        address.is_unspecified,
        address.is_reserved,
        address.is_loopback,
        address.is_link_local,
    ]


def flags_v6(address: IPv6Address) -> list[bool]:
    return [
        address.is_multicast,
        address.is_private,
        address.is_global,
        address.is_unspecified,
        address.is_reserved,
        address.is_loopback,
        address.is_link_local,
        address.is_site_local,
    ]


def show_flags() -> None:
    texts = ["8.8.8.8", "10.1.2.3", "100.64.0.1", "127.0.0.1", "169.254.1.1", "192.0.0.9", "192.0.0.8", "224.0.0.1"]
    for text in [*texts, "240.0.0.1", "255.255.255.255", "0.0.0.0", "172.32.0.1", "172.31.255.255"]:
        print(text, flags_v4(IPv4Address(text)))
    sixes = ["::", "::1", "2606:4700::1111", "fe80::1", "fec0::1", "fc00::1", "ff02::1", "2001:db8::1", "4000::1"]
    for text in [*sixes, "::ffff:10.0.0.1", "::ffff:8.8.8.8", "::ffff:100.64.0.1", "64:ff9b:1::1"]:
        print(text, flags_v6(IPv6Address(text)))


def show_texts() -> None:
    four, six = IPv4Address("127.0.0.1"), IPv6Address("2001:db8::1")
    print(four.version, four.max_prefixlen, four.compressed, four.exploded, four.reverse_pointer)
    print(six.version, six.max_prefixlen, six.compressed, six.exploded)
    print(six.reverse_pointer)
    print(f"{four}", f"{four:s}", f"{four:>12s}|", f"{four:b}", f"{four:#_b}", f"{four:x}", f"{four:#X}", f"{four:_n}")
    print(f"{six}", f"{six:x}", f"{six:#_x}", f"{six:n}", f"{six:X}", f"{six:_b}")
    try:
        print(f"{four:d}")
    except TypeError as error:
        print(error)
    scoped = IPv6Address("fe80::1%eth0")
    print(scoped, repr(scoped), scoped.scope_id, six.scope_id, scoped == IPv6Address("fe80::1"), scoped + 1)
    mapped = IPv6Address("::ffff:1.2.3.4")
    print(mapped.ipv4_mapped, six.ipv4_mapped)
    print(IPv6Address("2001:0:4136:e378:8000:63bf:3fff:fdd2").teredo, six.teredo)
    print(IPv6Address("2002:c000:204::1").sixtofour, six.sixtofour)


def show_interfaces() -> None:
    four = IPv4Interface("192.0.2.5/24")
    print(four, repr(four), four.ip, four.network, four.netmask, four.hostmask)
    print(four.with_prefixlen, four.with_netmask, four.with_hostmask, four.reverse_pointer)
    print(IPv4Interface("10.0.0.1"), IPv4Interface(("10.0.0.1", 8)))
    print(IPv4Interface(("10.0.0.1", "255.255.0.0")), four + 1)
    print(four == IPv4Interface("192.0.2.5/25"), four < IPv4Interface("192.0.2.5/25"))
    print(four < IPv4Interface("192.0.2.6/24"))
    six = IPv6Interface("2001:db8::5/64")
    print(six, repr(six), six.ip, six.network, six.netmask, six.hostmask)
    print(six.exploded, six.with_prefixlen, six.with_netmask, six.with_hostmask)
    print(IPv6Interface("::1/128").is_loopback, IPv6Interface("::1/64").is_loopback)
    print(IPv6Interface("::/0").is_unspecified)
    for text in ("10.0.0.1/33", "10.0.0.1/255.0.255.0", "10.0.0.1/", "10.0.0.1/8/8", "10.0.0/8"):
        try:
            print(IPv4Interface(text))
        except (AddressValueError, NetmaskValueError) as error:
            print(type(error).__name__, error)


def show_either() -> None:
    for text in ("10.0.0.1", "2001:db8::1", "example"):
        try:
            address = ipaddress.ip_address(text)
        except ValueError as error:
            print(error)
            continue
        if isinstance(address, IPv4Address):
            print("four", address.packed, address)
        else:
            print("six", address.exploded, address)
    print(ipaddress.ip_address(5), ipaddress.ip_address(2**40), repr(ipaddress.ip_interface("10.1.1.1/16")))
    for given in ("10.0.0.1/40", "::1/129"):
        try:
            print(ipaddress.ip_interface(given))
        except ValueError as error:
            print(error)


def main() -> None:
    show_parsing()
    show_numbers()
    show_arithmetic()
    show_flags()
    show_texts()
    show_interfaces()
    show_either()


if __name__ == "__main__":
    main()
