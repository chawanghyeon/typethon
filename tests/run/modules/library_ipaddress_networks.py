import ipaddress
from ipaddress import AddressValueError, IPv4Address, IPv4Network, IPv6Address, IPv6Network, NetmaskValueError


def show_parsing() -> None:
    texts = ["10.0.0.0/8", "10.0.0.0/255.0.0.0", "10.0.0.0/0.255.255.255", "10.0.0.1", "0.0.0.0/0", "10.0.0.1/8"]
    for text in [*texts, "10.0.0.0/33", "10.0.0.0/255.0.0.1", "10.0.0.0/8/8", "10.0.0/8", "10.0.0.0/", "10.0.0.0/08"]:
        try:
            print(repr(text), repr(IPv4Network(text)))
        except (AddressValueError, NetmaskValueError) as error:
            print(repr(text), type(error).__name__, error)
        except ValueError as error:
            print(repr(text), "ValueError", error)
    for text in ("2001:db8::/32", "::1", "::/0", "2001:db8::1/32", "::/129", "::/ffff::"):
        try:
            print(repr(text), repr(IPv6Network(text)))
        except NetmaskValueError as error:
            print(repr(text), "NetmaskValueError", error)
        except ValueError as error:
            print(repr(text), "ValueError", error)
    print(IPv4Network("10.1.2.3/8", strict=False), IPv4Network(("10.1.0.0", 16)))
    print(IPv4Network(("10.1.0.0", "255.255.0.0")))
    print(IPv4Network(3232235776), IPv6Network("2001:db8::ffff/64", False), IPv6Network(("::", 64)))


def show_parts() -> None:
    four = IPv4Network("192.0.2.0/28")
    print(four, four.network_address, four.broadcast_address, four.netmask, four.hostmask, four.prefixlen)
    print(four.num_addresses, four.version, four.max_prefixlen, four.compressed, four.exploded)
    print(four.with_prefixlen, four.with_netmask, four.with_hostmask, four.reverse_pointer)
    six = IPv6Network("2001:db8::/96")
    print(six, six.network_address, six.broadcast_address, six.netmask, six.hostmask, six.prefixlen)
    print(six.num_addresses, six.version, six.max_prefixlen, six.compressed, six.exploded)
    print(six.with_prefixlen, six.with_netmask, six.with_hostmask)


def show_items() -> None:
    four = IPv4Network("192.0.2.0/29")
    print(four[0], four[7], four[-1], four[-8])
    for n in (8, -9):
        try:
            print(four[n])
        except IndexError as error:
            print(error)
    print(list(four))
    print(list(four.hosts()))
    print([str(host) for host in IPv4Network("192.0.2.0/31").hosts()], list(IPv4Network("192.0.2.1/32").hosts()))
    six = IPv6Network("2001:db8::/126")
    print([str(host) for host in six.hosts()], [str(host) for host in IPv6Network("::2/127").hosts()], six[-1])
    print(IPv4Address("192.0.2.3") in four, IPv4Address("192.0.2.8") in four, IPv6Address("::1") in four)
    print(IPv6Address("2001:db8::3") in six, IPv6Address("2001:db8::4") in six)
    big = IPv6Network("2001:db8::/32")
    print(big[2**40], big[-1], IPv6Address("2001:db8:ffff::") in big)


def show_subnets() -> None:
    four = IPv4Network("192.0.2.0/24")
    print(list(four.subnets()), list(four.subnets(prefixlen_diff=2)), len(list(four.subnets(new_prefix=30))))
    print(four.supernet(), four.supernet(3), four.supernet(new_prefix=8), IPv4Network("0.0.0.0/0").supernet())
    print(list(IPv4Network("192.0.2.1/32").subnets()), list(IPv6Network("2001:db8::/32").subnets(new_prefix=34)))
    try:
        print(list(four.subnets(new_prefix=20)))
    except ValueError as error:
        print(error)
    try:
        print(four.supernet(new_prefix=28))
    except ValueError as error:
        print(error)
    for step in (-1, 9, 25):
        try:
            print(len(list(four.subnets(step))))
        except ValueError as error:
            print(error)
        try:
            print(four.supernet(max(step, 0)))
        except ValueError as error:
            print(error)
    try:
        print(list(four.subnets(prefixlen_diff=2, new_prefix=26)))
    except ValueError as error:
        print(error)


def show_relations() -> None:
    wide, narrow, other = IPv4Network("10.0.0.0/8"), IPv4Network("10.1.0.0/16"), IPv4Network("11.0.0.0/8")
    six = IPv6Network("2001:db8::/32")
    print(wide.overlaps(narrow), narrow.overlaps(wide), wide.overlaps(other), wide.overlaps(six))
    print(narrow.subnet_of(wide), wide.subnet_of(narrow), wide.supernet_of(narrow), narrow.supernet_of(other))
    print(wide.compare_networks(narrow), narrow.compare_networks(wide), wide.compare_networks(wide))
    for question in range(3):
        try:
            if question == 0:
                print(wide.subnet_of(six))  # type: ignore
            elif question == 1:
                print(wide.compare_networks(six))  # type: ignore
            else:
                print(list(wide.address_exclude(six)))  # type: ignore
        except TypeError as error:
            print(error)
    print(list(IPv4Network("192.0.2.0/28").address_exclude(IPv4Network("192.0.2.1/32"))))
    print(list(wide.address_exclude(wide)))
    print(list(IPv6Network("2001:db8::/125").address_exclude(IPv6Network("2001:db8::4/127"))))
    try:
        print(list(narrow.address_exclude(other)))
    except ValueError as error:
        print(error)
    print(wide == IPv4Network("10.0.0.0/8"), wide < narrow, narrow < other, wide >= other, wide != narrow)
    print(sorted([other, narrow, wide, IPv4Network("10.0.0.0/16")]))
    names = {wide: "wide", narrow: "narrow"}
    print(names[IPv4Network("10.1.0.0/16")], other in names, len({six, IPv6Network("2001:db8::/32")}))


def show_flags() -> None:
    fours = ["10.0.0.0/8", "10.0.0.0/7", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "224.0.0.0/4"]
    for text in [*fours, "8.8.8.0/24"]:
        four = IPv4Network(text)
        print(text, four.is_private, four.is_global, four.is_loopback, four.is_link_local, four.is_multicast)
        print(four.is_reserved, four.is_unspecified)
    sixes = ["fe80::/10", "fec0::/10", "ff00::/8", "fc00::/7", "::1/128", "::/128"]
    for text in [*sixes, "2606:4700::/32", "2001:db8::/32"]:
        six = IPv6Network(text)
        print(text, six.is_private, six.is_global, six.is_loopback, six.is_link_local, six.is_multicast)
        print(six.is_reserved, six.is_unspecified, six.is_site_local)


def show_ranges() -> None:
    first, last = IPv4Address("192.0.2.0"), IPv4Address("192.0.2.130")
    print(list(ipaddress.summarize_address_range(first, last)))
    print(list(ipaddress.summarize_address_range(IPv4Address("0.0.0.0"), IPv4Address("255.255.255.255"))))
    print(list(ipaddress.summarize_address_range(IPv6Address("2001:db8::1"), IPv6Address("2001:db8::9"))))
    try:
        print(list(ipaddress.summarize_address_range(last, first)))
    except ValueError as error:
        print(error)
    parts = [IPv4Network("192.0.2.128/25"), IPv4Network("192.0.2.0/25"), IPv4Network("192.0.2.4/30")]
    print(list(ipaddress.collapse_addresses(parts)))
    print(list(ipaddress.collapse_addresses([IPv6Network("2001:db8::/33"), IPv6Network("2001:db8:8000::/33")])))
    print(list(ipaddress.collapse_addresses([first, first + 1, first + 2, first + 5])))  # type: ignore
    print(list(ipaddress.collapse_addresses([IPv6Address("::3"), IPv6Address("::2")])))  # type: ignore


def show_either() -> None:
    for text in ("10.0.0.0/8", "2001:db8::/32", "10.0.0.0/40", "nothing"):
        try:
            network = ipaddress.ip_network(text)
        except ValueError as error:
            print(error)
            continue
        if isinstance(network, IPv4Network):
            print("four", network.num_addresses, network)
        else:
            print("six", network.exploded, network)
    print(repr(ipaddress.ip_network("10.1.1.1/8", strict=False)))
    try:
        print(ipaddress.ip_network("10.1.1.1/8"))
    except ValueError as error:
        print(error)


def main() -> None:
    show_parsing()
    show_parts()
    show_items()
    show_subnets()
    show_relations()
    show_flags()
    show_ranges()
    show_either()


if __name__ == "__main__":
    main()
