from __future__ import annotations

from collections.abc import Iterator
from typing import Final, Self

from typethon.libraries.ipaddress.words.definitions import (
    WORD,
    AddressValueError,
    Block,
    NetmaskValueError,
    Words,
    address_given,
    address_pointer,
    address_text,
    as_v4,
    bare_text,
    blocks_between,
    carrier,
    collapsed,
    crossed,
    cut,
    exploded_v6,
    formatted,
    host_range,
    interface_given,
    is_mapped,
    joined,
    link_local,
    long_text,
    loopback,
    low_ones,
    moved,
    multicast,
    net_mask,
    network_given,
    packed_words,
    plus,
    pointer_v4,
    pointer_v6,
    private,
    private_block,
    reduced,
    reserved,
    site_local,
    starts,
    unspecified,
    v6_words,
    version_of,
)

PYTHON: Final = 311
IPV4LENGTH: Final = 32
IPV6LENGTH: Final = 128


class BaseAddress:
    def __init__(self, words: Words, bits: int, prefix: int, scope: str | None) -> None:
        self.words: Words = words
        self.bits: int = bits
        self.prefix: int = prefix
        self.scope: str | None = scope

    def __str__(self) -> str:
        return address_text(self.words, self.bits, self.scope)

    def __int__(self) -> int:
        if self.words[0] != 0 or self.words[1] != 0 or self.words[2] >> 31 != 0:
            raise OverflowError("this IPv6 address does not fit in the 64 bits of an int; read its bytes as `packed`")
        return (self.words[2] << 32) | self.words[3]

    def order(self) -> tuple[Words, int, Words]:
        return cut(self.words, self.bits - self.prefix), self.prefix, self.words

    def __eq__(self, other: Self) -> bool:
        return self.words == other.words and self.prefix == other.prefix and self.scope == other.scope

    def __lt__(self, other: Self) -> bool:
        return self.order() < other.order()

    def __le__(self, other: Self) -> bool:
        return self.order() < other.order() or (self.order() == other.order() and self.scope == other.scope)

    def __gt__(self, other: Self) -> bool:
        return self.order() > other.order() or (self.order() == other.order() and self.scope != other.scope)

    def __ge__(self, other: Self) -> bool:
        return self.order() >= other.order()

    @property
    def version(self) -> int:
        return version_of(self.bits)

    @property
    def max_prefixlen(self) -> int:
        return self.bits

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def packed(self) -> bytes:
        return self.words[3].to_bytes(4, "big") if self.bits == 32 else packed_words(self.words)

    @property
    def is_multicast(self) -> bool:
        return multicast(self.words, self.bits)

    @property
    def is_reserved(self) -> bool:
        return reserved(self.words, self.bits)

    @property
    def is_link_local(self) -> bool:
        return link_local(self.words, self.bits)

    @property
    def is_private(self) -> bool:
        return private(self.words, self.bits)

    @property
    def is_global(self) -> bool:
        if as_v4(self.words, self.bits) and carrier(self.words):
            return False
        return not private(self.words, self.bits)

    @property
    def is_unspecified(self) -> bool:
        return unspecified(self.words, self.bits)

    @property
    def is_loopback(self) -> bool:
        return loopback(self.words, self.bits)


class BaseV4(BaseAddress):
    @property
    def exploded(self) -> str:
        return str(self)

    @property
    def reverse_pointer(self) -> str:
        return pointer_v4(str(self))

    @property
    def ipv6_mapped(self) -> IPv6Address:
        if PYTHON < 313:
            raise AttributeError("'IPv4Address' object has no attribute 'ipv6_mapped'")
        return IPv6Address(0, words=(0, 0, 65535, self.words[3]))


class BaseV6(BaseAddress):
    @property
    def exploded(self) -> str:
        if PYTHON < 313 and self.scope is not None:
            return long_text(v6_words(str(self)))
        return exploded_v6(self.words, self.scope, "")

    @property
    def reverse_pointer(self) -> str:
        return address_pointer(self.words, self.exploded)

    @property
    def scope_id(self) -> str | None:
        return self.scope

    @property
    def is_site_local(self) -> bool:
        return site_local(self.words)

    @property
    def ipv4_mapped(self) -> IPv4Address | None:
        return IPv4Address(self.words[3]) if is_mapped(self.words, 128) else None

    @property
    def teredo(self) -> tuple[IPv4Address, IPv4Address] | None:
        if self.words[0] != 0x20010000:
            return None
        return IPv4Address(self.words[1]), IPv4Address(self.words[3] ^ WORD)

    @property
    def sixtofour(self) -> IPv4Address | None:
        if self.words[0] >> 16 != 0x2002:
            return None
        return IPv4Address(((self.words[0] & 65535) << 16) | (self.words[1] >> 16))


class IPv4Address(BaseV4):
    def __init__(self, address: int | str | bytes, *, words: Words | None = None) -> None:
        found, _ = address_given(address, 32, words, None)
        super().__init__(found, 32, 32, None)

    def __repr__(self) -> str:
        return f"IPv4Address({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.words, 32, str(self), spec, "IPv4Address")

    def __add__(self, other: int) -> IPv4Address:
        return IPv4Address(0, words=moved(self.words, other, 32))

    def __sub__(self, other: int) -> IPv4Address:
        return IPv4Address(0, words=moved(self.words, -other, 32))

    def hash_value(self) -> int:
        return self.words[3]


class IPv6Address(BaseV6):
    def __init__(self, address: int | str | bytes, *, words: Words | None = None, scope: str | None = None) -> None:
        found, zone = address_given(address, 128, words, scope)
        super().__init__(found, 128, 128, zone)

    def __repr__(self) -> str:
        return f"IPv6Address({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.words, 128, str(self), spec, "IPv6Address")

    def __add__(self, other: int) -> IPv6Address:
        return IPv6Address(0, words=moved(self.words, other, 128))

    def __sub__(self, other: int) -> IPv6Address:
        return IPv6Address(0, words=moved(self.words, -other, 128))

    def hash_value(self) -> int:
        return hash((reduced(self.words), self.scope))


class IPv4Interface(BaseV4):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        *,
        words: Words | None = None,
    ) -> None:
        found, prefix, _ = interface_given(address, 32, words)
        super().__init__(found, 32, prefix, None)

    def __str__(self) -> str:
        return self.with_prefixlen

    def __repr__(self) -> str:
        return f"IPv4Interface({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.words, 32, str(self), spec, "IPv4Interface")

    def __add__(self, other: int) -> IPv4Interface:
        return IPv4Interface(0, words=moved(self.words, other, 32))

    def __sub__(self, other: int) -> IPv4Interface:
        return IPv4Interface(0, words=moved(self.words, -other, 32))

    def hash_value(self) -> int:
        return hash((self.words[3], self.prefix, cut(self.words, 32 - self.prefix)[3]))

    @property
    def ip(self) -> IPv4Address:
        return IPv4Address(0, words=self.words)

    @property
    def network(self) -> IPv4Network:
        return IPv4Network(0, made=(cut(self.words, 32 - self.prefix), self.prefix, None))

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(0, words=net_mask(32, self.prefix))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(0, words=low_ones(32 - self.prefix))

    @property
    def with_prefixlen(self) -> str:
        return f"{bare_text(self.words, 32)}/{self.prefix}"

    @property
    def with_netmask(self) -> str:
        return f"{bare_text(self.words, 32)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{bare_text(self.words, 32)}/{self.hostmask}"


class IPv6Interface(BaseV6):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        *,
        words: Words | None = None,
    ) -> None:
        found, prefix, zone = interface_given(address, 128, words)
        super().__init__(found, 128, prefix, zone)

    def __str__(self) -> str:
        return f"{address_text(self.words, 128, self.scope)}/{self.prefix}"

    def __repr__(self) -> str:
        return f"IPv6Interface({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.words, 128, str(self), spec, "IPv6Interface")

    def __add__(self, other: int) -> IPv6Interface:
        return IPv6Interface(0, words=moved(self.words, other, 128))

    def __sub__(self, other: int) -> IPv6Interface:
        return IPv6Interface(0, words=moved(self.words, -other, 128))

    def hash_value(self) -> int:
        return hash((reduced(self.words), self.prefix, reduced(cut(self.words, 128 - self.prefix))))

    @property
    def ip(self) -> IPv6Address:
        return IPv6Address(0, words=self.words)

    @property
    def network(self) -> IPv6Network:
        first = cut(self.words, 128 - self.prefix)
        return IPv6Network(0, made=(first, self.prefix, self.scope if first == self.words else None))

    @property
    def netmask(self) -> IPv6Address:
        return IPv6Address(0, words=net_mask(128, self.prefix))

    @property
    def hostmask(self) -> IPv6Address:
        return IPv6Address(0, words=low_ones(128 - self.prefix))

    @property
    def exploded(self) -> str:
        return exploded_v6(self.words, None if PYTHON < 313 else self.scope, f"/{self.prefix}")

    @property
    def with_prefixlen(self) -> str:
        return f"{bare_text(self.words, 128)}/{self.prefix}"

    @property
    def with_netmask(self) -> str:
        return f"{bare_text(self.words, 128)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{bare_text(self.words, 128)}/{self.hostmask}"

    @property
    def is_unspecified(self) -> bool:
        return self.words == (0, 0, 0, 0) and self.network.is_unspecified

    @property
    def is_loopback(self) -> bool:
        return loopback(self.words, 128) and self.network.is_loopback


def address_side(other: IPv4Address | IPv6Address | IPv4Interface | IPv6Interface) -> tuple[Words, int]:
    if isinstance(other, IPv4Address):
        return other.words, 32
    if isinstance(other, IPv4Interface):
        return other.words, 32
    if isinstance(other, IPv6Address):
        return other.words, 128
    return other.words, 128


def network_side(other: IPv4Network | IPv6Network) -> tuple[Words, int, int]:
    if isinstance(other, IPv4Network):
        return other.first, other.prefix, 32
    return other.first, other.prefix, 128


class BaseNetwork:
    def __init__(self, first: Words, bits: int, prefix: int, scope: str | None) -> None:
        self.first: Words = first
        self.bits: int = bits
        self.prefix: int = prefix
        self.scope: str | None = scope

    def last(self) -> Words:
        return joined(self.first, low_ones(self.bits - self.prefix))

    def same_start(self, other: Self) -> bool:
        return self.first == other.first and self.scope == other.scope

    def start_text(self) -> str:
        return address_text(self.first, self.bits, self.scope)

    def __str__(self) -> str:
        return f"{self.start_text()}/{self.prefix}"

    def __eq__(self, other: Self) -> bool:
        return self.first == other.first and self.prefix == other.prefix and self.scope == other.scope

    def __lt__(self, other: Self) -> bool:
        return self.prefix < other.prefix if self.same_start(other) else self.first < other.first

    def __le__(self, other: Self) -> bool:
        return self.prefix <= other.prefix if self.same_start(other) else self.first < other.first

    def __gt__(self, other: Self) -> bool:
        return self.prefix > other.prefix if self.same_start(other) else self.first >= other.first

    def __ge__(self, other: Self) -> bool:
        return self.prefix >= other.prefix if self.same_start(other) else self.first >= other.first

    def __contains__(self, other: IPv4Address | IPv6Address | IPv4Interface | IPv6Interface) -> bool:
        words, bits = address_side(other)
        return bits == self.bits and cut(words, bits - self.prefix) == self.first

    @property
    def version(self) -> int:
        return version_of(self.bits)

    @property
    def max_prefixlen(self) -> int:
        return self.bits

    @property
    def prefixlen(self) -> int:
        return self.prefix

    @property
    def num_addresses(self) -> int:
        if self.bits - self.prefix > 62:
            raise OverflowError(f"the number of addresses in {self!s} does not fit in the 64 bits of an int")
        return 1 << (self.bits - self.prefix)

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def exploded(self) -> str:
        if self.bits == 32:
            return str(self)
        return f"{long_text(v6_words(self.start_text()))}/{self.prefix}"

    @property
    def reverse_pointer(self) -> str:
        return pointer_v4(str(self)) if self.bits == 32 else pointer_v6(self.exploded)

    @property
    def with_prefixlen(self) -> str:
        return str(self)

    @property
    def with_netmask(self) -> str:
        return f"{self.start_text()}/{address_text(net_mask(self.bits, self.prefix), self.bits, None)}"

    @property
    def with_hostmask(self) -> str:
        return f"{self.start_text()}/{address_text(low_ones(self.bits - self.prefix), self.bits, None)}"

    @property
    def is_multicast(self) -> bool:
        return multicast(self.first, self.bits) and multicast(self.last(), self.bits)

    @property
    def is_reserved(self) -> bool:
        return reserved(self.first, self.bits) and reserved(self.last(), self.bits)

    @property
    def is_link_local(self) -> bool:
        return link_local(self.first, self.bits) and link_local(self.last(), self.bits)

    @property
    def is_private(self) -> bool:
        return private_block(self.first, self.last(), self.bits)

    @property
    def is_global(self) -> bool:
        if self.bits == 32 and carrier(self.first) and carrier(self.last()):
            return False
        return not private_block(self.first, self.last(), self.bits)

    @property
    def is_unspecified(self) -> bool:
        return unspecified(self.first, self.bits) and unspecified(self.last(), self.bits)

    @property
    def is_loopback(self) -> bool:
        return loopback(self.first, self.bits) and loopback(self.last(), self.bits)

    def nth(self, n: int) -> Words:
        first, last = self.first, self.last()
        over, words = plus(first, n) if n >= 0 else plus(last, n + 1)
        if over != 0 or words > last or words < first:
            raise IndexError("address out of range")
        return words

    def overlaps(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        free = self.bits - min(self.prefix, prefix)
        return bits == self.bits and cut(self.first, free) == cut(first, free)

    def subnet_of(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        if bits != self.bits:
            raise TypeError(f"{self!s} and {other} are not of the same version")
        return prefix <= self.prefix and cut(self.first, bits - prefix) == first

    def supernet_of(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        if bits != self.bits:
            raise TypeError(f"{other} and {self!s} are not of the same version")
        return self.prefix <= prefix and cut(first, bits - self.prefix) == self.first

    def compare_networks(self, other: IPv4Network | IPv6Network) -> int:
        first, prefix, bits = network_side(other)
        if bits != self.bits:
            raise TypeError(f"{self!s} and {other} are not of the same type")
        if self.first == first and self.prefix == prefix:
            return 0
        return -1 if (self.first, self.prefix) < (first, prefix) else 1

    def longer(self, prefixlen_diff: int, new_prefix: int | None) -> int:
        if self.prefix == self.bits:
            return self.bits
        more = prefixlen_diff
        if new_prefix is not None:
            if new_prefix < self.prefix:
                raise ValueError("new prefix must be longer")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            more = new_prefix - self.prefix
        if more < 0:
            raise ValueError("prefix length diff must be > 0")
        if self.prefix + more > self.bits:
            raise ValueError(f"prefix length diff {self.prefix + more} is invalid for netblock {self!s}")
        return self.prefix + more

    def shorter(self, prefixlen_diff: int, new_prefix: int | None) -> int:
        if self.prefix == 0:
            return 0
        less = prefixlen_diff
        if new_prefix is not None:
            if new_prefix > self.prefix:
                raise ValueError("new prefix must be shorter")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            less = self.prefix - new_prefix
        if less > self.prefix:
            raise ValueError(f"current prefixlen is {self.prefix}, cannot have a prefixlen_diff of {less}")
        if less < 0:
            raise ValueError("negative shift count")
        return self.prefix - less

    def left_without(self, other: IPv4Network | IPv6Network) -> list[Block]:
        first, prefix, bits = network_side(other)
        if bits != self.bits:
            raise TypeError(f"{self!s} and {other} are not of the same version")
        if prefix < self.prefix or cut(first, bits - self.prefix) != self.first:
            raise ValueError(f"{other} not contained in {self!s}")
        out: list[Block] = []
        for length in range(self.prefix + 1, prefix + 1):
            free = bits - length
            out.append((crossed(cut(first, free), crossed(low_ones(free + 1), low_ones(free))), length))
        return out


class IPv4Network(BaseNetwork):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        strict: bool = True,
        *,
        made: tuple[Words, int, str | None] | None = None,
    ) -> None:
        first, prefix, _ = network_given(address, strict, 32, made)
        super().__init__(first, 32, prefix, None)

    def __repr__(self) -> str:
        return f"IPv4Network({str(self)!r})"

    def hash_value(self) -> int:
        return hash((self.first[3], net_mask(32, self.prefix)[3]))

    def __getitem__(self, n: int) -> IPv4Address:
        return IPv4Address(0, words=self.nth(n))

    def __iter__(self) -> Iterator[IPv4Address]:
        for words in starts(self.first, self.last(), 0):
            yield IPv4Address(0, words=words)

    @property
    def network_address(self) -> IPv4Address:
        return IPv4Address(0, words=self.first)

    @property
    def broadcast_address(self) -> IPv4Address:
        return IPv4Address(0, words=self.last())

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(0, words=net_mask(32, self.prefix))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(0, words=low_ones(32 - self.prefix))

    def hosts(self) -> Iterator[IPv4Address]:
        first, last = host_range(self.first, self.last(), 32)
        for words in starts(first, last, 0):
            yield IPv4Address(0, words=words)

    def subnets(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> Iterator[IPv4Network]:
        prefix = self.longer(prefixlen_diff, new_prefix)
        for first in starts(self.first, self.last(), 32 - prefix):
            yield IPv4Network(0, made=(first, prefix, None))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> IPv4Network:
        prefix = self.shorter(prefixlen_diff, new_prefix)
        return IPv4Network(0, made=(cut(self.first, 32 - prefix), prefix, None))

    def address_exclude(self, other: IPv4Network | IPv6Network) -> Iterator[IPv4Network]:
        for first, prefix in self.left_without(other):
            yield IPv4Network(0, made=(first, prefix, None))


class IPv6Network(BaseNetwork):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        strict: bool = True,
        *,
        made: tuple[Words, int, str | None] | None = None,
    ) -> None:
        first, prefix, zone = network_given(address, strict, 128, made)
        super().__init__(first, 128, prefix, zone)

    def __repr__(self) -> str:
        return f"IPv6Network({str(self)!r})"

    def hash_value(self) -> int:
        return hash((reduced(self.first), reduced(net_mask(128, self.prefix))))

    def __getitem__(self, n: int) -> IPv6Address:
        return IPv6Address(0, words=self.nth(n))

    def __iter__(self) -> Iterator[IPv6Address]:
        for words in starts(self.first, self.last(), 0):
            yield IPv6Address(0, words=words)

    @property
    def network_address(self) -> IPv6Address:
        return IPv6Address(0, words=self.first, scope=self.scope)

    @property
    def broadcast_address(self) -> IPv6Address:
        return IPv6Address(0, words=self.last())

    @property
    def netmask(self) -> IPv6Address:
        return IPv6Address(0, words=net_mask(128, self.prefix))

    @property
    def hostmask(self) -> IPv6Address:
        return IPv6Address(0, words=low_ones(128 - self.prefix))

    @property
    def is_site_local(self) -> bool:
        return site_local(self.first) and site_local(self.last())

    def hosts(self) -> Iterator[IPv6Address]:
        first, last = host_range(self.first, self.last(), 128)
        zone = self.scope if self.prefix == 128 else None
        for words in starts(first, last, 0):
            yield IPv6Address(0, words=words, scope=zone)

    def subnets(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> Iterator[IPv6Network]:
        prefix = self.longer(prefixlen_diff, new_prefix)
        zone = self.scope if self.prefix == 128 else None
        for first in starts(self.first, self.last(), 128 - prefix):
            yield IPv6Network(0, made=(first, prefix, zone))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> IPv6Network:
        prefix = self.shorter(prefixlen_diff, new_prefix)
        zone = self.scope if self.prefix == 0 else None
        return IPv6Network(0, made=(cut(self.first, 128 - prefix), prefix, zone))

    def address_exclude(self, other: IPv4Network | IPv6Network) -> Iterator[IPv6Network]:
        for first, prefix in self.left_without(other):
            yield IPv6Network(0, made=(first, prefix, None))


def ip_address(address: int | str | bytes) -> IPv4Address | IPv6Address:
    try:
        return IPv4Address(address)
    except AddressValueError:
        pass
    try:
        return IPv6Address(address)
    except AddressValueError:
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 address")


def ip_network(
    address: int | str | bytes | tuple[int | str | bytes, int | str], strict: bool = True
) -> IPv4Network | IPv6Network:
    try:
        return IPv4Network(address, strict)
    except (AddressValueError, NetmaskValueError):
        pass
    try:
        return IPv6Network(address, strict)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 network")


def ip_interface(
    address: int | str | bytes | tuple[int | str | bytes, int | str],
) -> IPv4Interface | IPv6Interface:
    try:
        return IPv4Interface(address)
    except (AddressValueError, NetmaskValueError):
        pass
    try:
        return IPv6Interface(address)
    except (AddressValueError, NetmaskValueError):
        pass
    raise ValueError(f"{address!r} does not appear to be an IPv4 or IPv6 interface")


def v4_int_to_packed(address: int) -> bytes:
    if address < 0 or address > WORD:
        raise ValueError("Address negative or too large for IPv4")
    return address.to_bytes(4, "big")


def v6_int_to_packed(address: int) -> bytes:
    if address < 0:
        raise ValueError("Address negative or too large for IPv6")
    return address.to_bytes(16, "big")


def summarize_address_range(first: IPv4Address, last: IPv4Address) -> Iterator[IPv4Network]:
    if first > last:
        raise ValueError("last IP address must be greater than first")
    for words, prefix in blocks_between(first.words, last.words, 32):
        yield IPv4Network(0, made=(words, prefix, None))


def summarize_address_range__v6(first: IPv6Address, last: IPv6Address) -> Iterator[IPv6Network]:
    if first > last:
        raise ValueError("last IP address must be greater than first")
    for words, prefix in blocks_between(first.words, last.words, 128):
        yield IPv6Network(0, made=(words, prefix, None))


def collapse_addresses(addresses: list[IPv4Network]) -> Iterator[IPv4Network]:
    for words, prefix in collapsed([(network.first, network.prefix) for network in addresses], 32):
        yield IPv4Network(0, made=(words, prefix, None))


def collapse_addresses__v6(addresses: list[IPv6Network]) -> Iterator[IPv6Network]:
    for words, prefix in collapsed([(network.first, network.prefix) for network in addresses], 128):
        yield IPv6Network(0, made=(words, prefix, None))


def collapse_addresses__v4_addresses(addresses: list[IPv4Address]) -> Iterator[IPv4Network]:
    for words, prefix in collapsed([(address.words, 32) for address in addresses], 32):
        yield IPv4Network(0, made=(words, prefix, None))


def collapse_addresses__v6_addresses(addresses: list[IPv6Address]) -> Iterator[IPv6Network]:
    for words, prefix in collapsed([(address.words, 128) for address in addresses], 128):
        yield IPv6Network(0, made=(words, prefix, None))


__all__ = [
    "IPV4LENGTH",
    "IPV6LENGTH",
    "AddressValueError",
    "IPv4Address",
    "IPv4Interface",
    "IPv4Network",
    "IPv6Address",
    "IPv6Interface",
    "IPv6Network",
    "NetmaskValueError",
    "collapse_addresses",
    "ip_address",
    "ip_interface",
    "ip_network",
    "summarize_address_range",
    "v4_int_to_packed",
    "v6_int_to_packed",
]
