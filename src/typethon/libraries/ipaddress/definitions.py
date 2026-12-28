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
    cleared,
    collapsed,
    crossed,
    exploded_v6,
    formatted,
    host_range,
    interface_given,
    ip_version,
    is_mapped,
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
    united,
    unspecified,
    v6_words,
)

PYTHON: Final = 311
IPV4LENGTH: Final = 32
IPV6LENGTH: Final = 128
SEES_UNSPECIFIED: int = 0


class BaseAddress:
    def __init__(self, words: Words, bits: int, prefix: int, scope: str | None) -> None:
        self.ttw__words: Words = words
        self.ttw__bits: int = bits
        self.ttw__prefix: int = prefix
        self.ttw__scope: str | None = scope

    def __str__(self) -> str:
        return address_text(self.ttw__words, self.ttw__bits, self.ttw__scope)

    def __int__(self) -> int:
        if self.ttw__words[0] != 0 or self.ttw__words[1] != 0 or self.ttw__words[2] >> 31 != 0:
            raise OverflowError("this IPv6 address does not fit in the 64 bits of an int; read its bytes as `packed`")
        return (self.ttw__words[2] << 32) | self.ttw__words[3]

    def ttw__order(self) -> tuple[Words, int, Words]:
        return cleared(self.ttw__words, self.ttw__bits - self.ttw__prefix), self.ttw__prefix, self.ttw__words

    def __eq__(self, other: Self) -> bool:
        return (
            self.ttw__words == other.ttw__words
            and self.ttw__prefix == other.ttw__prefix
            and self.ttw__scope == other.ttw__scope
        )

    def __lt__(self, other: Self) -> bool:
        return self.ttw__order() < other.ttw__order()

    def __le__(self, other: Self) -> bool:
        return self.ttw__order() < other.ttw__order() or (
            self.ttw__order() == other.ttw__order() and self.ttw__scope == other.ttw__scope
        )

    def __gt__(self, other: Self) -> bool:
        return self.ttw__order() > other.ttw__order() or (
            self.ttw__order() == other.ttw__order() and self.ttw__scope != other.ttw__scope
        )

    def __ge__(self, other: Self) -> bool:
        return self.ttw__order() >= other.ttw__order()

    @property
    def version(self) -> int:
        return ip_version(self.ttw__bits)

    @property
    def max_prefixlen(self) -> int:
        return self.ttw__bits

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def packed(self) -> bytes:
        return self.ttw__words[3].to_bytes(4, "big") if self.ttw__bits == 32 else packed_words(self.ttw__words)

    @property
    def is_multicast(self) -> bool:
        return multicast(self.ttw__words, self.ttw__bits)

    @property
    def is_reserved(self) -> bool:
        return reserved(self.ttw__words, self.ttw__bits)

    @property
    def is_link_local(self) -> bool:
        return link_local(self.ttw__words, self.ttw__bits)

    @property
    def is_private(self) -> bool:
        return private(self.ttw__words, self.ttw__bits)

    @property
    def is_global(self) -> bool:
        if as_v4(self.ttw__words, self.ttw__bits) and carrier(self.ttw__words):
            return False
        return not private(self.ttw__words, self.ttw__bits)

    @property
    def is_unspecified(self) -> bool:
        return unspecified(self.ttw__words, self.ttw__bits)

    @property
    def is_loopback(self) -> bool:
        return loopback(self.ttw__words, self.ttw__bits)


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
        return IPv6Address(0, ttw__words=(0, 0, 65535, self.ttw__words[3]))


class BaseV6(BaseAddress):
    @property
    def exploded(self) -> str:
        if PYTHON < 313 and self.ttw__scope is not None:
            return long_text(v6_words(str(self)))
        return exploded_v6(self.ttw__words, self.ttw__scope, "")

    @property
    def reverse_pointer(self) -> str:
        return address_pointer(self.ttw__words, self.exploded)

    @property
    def scope_id(self) -> str | None:
        return self.ttw__scope

    @property
    def is_site_local(self) -> bool:
        return site_local(self.ttw__words)

    @property
    def ipv4_mapped(self) -> IPv4Address | None:
        return IPv4Address(self.ttw__words[3]) if is_mapped(self.ttw__words, 128) else None

    @property
    def teredo(self) -> tuple[IPv4Address, IPv4Address] | None:
        if self.ttw__words[0] != 0x20010000:
            return None
        return IPv4Address(self.ttw__words[1]), IPv4Address(self.ttw__words[3] ^ WORD)

    @property
    def sixtofour(self) -> IPv4Address | None:
        if self.ttw__words[0] >> 16 != 0x2002:
            return None
        return IPv4Address(((self.ttw__words[0] & 65535) << 16) | (self.ttw__words[1] >> 16))


class IPv4Address(BaseV4):
    def __init__(self, address: int | str | bytes, *, ttw__words: Words | None = None) -> None:
        found, _ = address_given(address, 32, ttw__words, None)
        super().__init__(found, 32, 32, None)

    def __repr__(self) -> str:
        return f"IPv4Address({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.ttw__words, 32, str(self), spec, "IPv4Address")

    def __add__(self, other: int) -> IPv4Address:
        return IPv4Address(0, ttw__words=moved(self.ttw__words, other, 32))

    def __sub__(self, other: int) -> IPv4Address:
        return IPv4Address(0, ttw__words=moved(self.ttw__words, -other, 32))

    def ttw__hash_value(self) -> int:
        return self.ttw__words[3]


class IPv6Address(BaseV6):
    def __init__(
        self, address: int | str | bytes, *, ttw__words: Words | None = None, ttw__scope: str | None = None
    ) -> None:
        found, zone = address_given(address, 128, ttw__words, ttw__scope)
        super().__init__(found, 128, 128, zone)

    def __repr__(self) -> str:
        return f"IPv6Address({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.ttw__words, 128, str(self), spec, "IPv6Address")

    def __add__(self, other: int) -> IPv6Address:
        return IPv6Address(0, ttw__words=moved(self.ttw__words, other, 128))

    def __sub__(self, other: int) -> IPv6Address:
        return IPv6Address(0, ttw__words=moved(self.ttw__words, -other, 128))

    def ttw__hash_value(self) -> int:
        return hash((reduced(self.ttw__words), self.ttw__scope))


class IPv4Interface(BaseV4):
    def __init__(
        self, address: int | str | bytes | tuple[int | str | bytes, int | str], *, ttw__words: Words | None = None
    ) -> None:
        found, prefix, _ = interface_given(address, 32, ttw__words)
        super().__init__(found, 32, prefix, None)

    def __str__(self) -> str:
        return self.with_prefixlen

    def __repr__(self) -> str:
        return f"IPv4Interface({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.ttw__words, 32, str(self), spec, "IPv4Interface")

    def __add__(self, other: int) -> IPv4Interface:
        return IPv4Interface(0, ttw__words=moved(self.ttw__words, other, 32))

    def __sub__(self, other: int) -> IPv4Interface:
        return IPv4Interface(0, ttw__words=moved(self.ttw__words, -other, 32))

    def ttw__hash_value(self) -> int:
        return hash((self.ttw__words[3], self.ttw__prefix, cleared(self.ttw__words, 32 - self.ttw__prefix)[3]))

    @property
    def ip(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=self.ttw__words)

    @property
    def network(self) -> IPv4Network:
        return IPv4Network(0, ttw__made=(cleared(self.ttw__words, 32 - self.ttw__prefix), self.ttw__prefix, None))

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=net_mask(32, self.ttw__prefix))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=low_ones(32 - self.ttw__prefix))

    @property
    def with_prefixlen(self) -> str:
        return f"{bare_text(self.ttw__words, 32)}/{self.ttw__prefix}"

    @property
    def with_netmask(self) -> str:
        return f"{bare_text(self.ttw__words, 32)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{bare_text(self.ttw__words, 32)}/{self.hostmask}"

    @property
    def is_unspecified(self) -> bool:
        return SEES_UNSPECIFIED == 1 and self.ttw__words[3] == 0 and self.network.is_unspecified


class IPv6Interface(BaseV6):
    def __init__(
        self, address: int | str | bytes | tuple[int | str | bytes, int | str], *, ttw__words: Words | None = None
    ) -> None:
        found, prefix, zone = interface_given(address, 128, ttw__words)
        super().__init__(found, 128, prefix, zone)

    def __str__(self) -> str:
        return f"{address_text(self.ttw__words, 128, self.ttw__scope)}/{self.ttw__prefix}"

    def __repr__(self) -> str:
        return f"IPv6Interface({str(self)!r})"

    def __format__(self, spec: str) -> str:
        return formatted(self.ttw__words, 128, str(self), spec, "IPv6Interface")

    def __add__(self, other: int) -> IPv6Interface:
        return IPv6Interface(0, ttw__words=moved(self.ttw__words, other, 128))

    def __sub__(self, other: int) -> IPv6Interface:
        return IPv6Interface(0, ttw__words=moved(self.ttw__words, -other, 128))

    def ttw__hash_value(self) -> int:
        return hash(
            (reduced(self.ttw__words), self.ttw__prefix, reduced(cleared(self.ttw__words, 128 - self.ttw__prefix)))
        )

    @property
    def ip(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=self.ttw__words)

    @property
    def network(self) -> IPv6Network:
        first = cleared(self.ttw__words, 128 - self.ttw__prefix)
        return IPv6Network(
            0, ttw__made=(first, self.ttw__prefix, self.ttw__scope if first == self.ttw__words else None)
        )

    @property
    def netmask(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=net_mask(128, self.ttw__prefix))

    @property
    def hostmask(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=low_ones(128 - self.ttw__prefix))

    @property
    def exploded(self) -> str:
        return exploded_v6(self.ttw__words, None if PYTHON < 313 else self.ttw__scope, f"/{self.ttw__prefix}")

    @property
    def with_prefixlen(self) -> str:
        return f"{bare_text(self.ttw__words, 128)}/{self.ttw__prefix}"

    @property
    def with_netmask(self) -> str:
        return f"{bare_text(self.ttw__words, 128)}/{self.netmask}"

    @property
    def with_hostmask(self) -> str:
        return f"{bare_text(self.ttw__words, 128)}/{self.hostmask}"

    @property
    def is_unspecified(self) -> bool:
        return self.ttw__words == (0, 0, 0, 0) and self.network.is_unspecified

    @property
    def is_loopback(self) -> bool:
        return loopback(self.ttw__words, 128) and self.network.is_loopback


def address_side(other: IPv4Address | IPv6Address | IPv4Interface | IPv6Interface) -> tuple[Words, int]:
    if isinstance(other, IPv4Address):
        return other.ttw__words, 32
    if isinstance(other, IPv4Interface):
        return other.ttw__words, 32
    if isinstance(other, IPv6Address):
        return other.ttw__words, 128
    return other.ttw__words, 128


def network_side(other: IPv4Network | IPv6Network) -> tuple[Words, int, int]:
    if isinstance(other, IPv4Network):
        return other.ttw__first, other.ttw__prefix, 32
    return other.ttw__first, other.ttw__prefix, 128


class BaseNetwork:
    def __init__(self, first: Words, bits: int, prefix: int, scope: str | None) -> None:
        self.ttw__first: Words = first
        self.ttw__bits: int = bits
        self.ttw__prefix: int = prefix
        self.ttw__scope: str | None = scope

    def ttw__last(self) -> Words:
        return united(self.ttw__first, low_ones(self.ttw__bits - self.ttw__prefix))

    def ttw__same_start(self, other: Self) -> bool:
        return self.ttw__first == other.ttw__first and self.ttw__scope == other.ttw__scope

    def ttw__start_text(self) -> str:
        return address_text(self.ttw__first, self.ttw__bits, self.ttw__scope)

    def __str__(self) -> str:
        return f"{self.ttw__start_text()}/{self.ttw__prefix}"

    def __eq__(self, other: Self) -> bool:
        return (
            self.ttw__first == other.ttw__first
            and self.ttw__prefix == other.ttw__prefix
            and self.ttw__scope == other.ttw__scope
        )

    def __lt__(self, other: Self) -> bool:
        return (
            self.ttw__prefix < other.ttw__prefix if self.ttw__same_start(other) else self.ttw__first < other.ttw__first
        )

    def __le__(self, other: Self) -> bool:
        return (
            self.ttw__prefix <= other.ttw__prefix if self.ttw__same_start(other) else self.ttw__first < other.ttw__first
        )

    def __gt__(self, other: Self) -> bool:
        return (
            self.ttw__prefix > other.ttw__prefix if self.ttw__same_start(other) else self.ttw__first >= other.ttw__first
        )

    def __ge__(self, other: Self) -> bool:
        return (
            self.ttw__prefix >= other.ttw__prefix
            if self.ttw__same_start(other)
            else self.ttw__first >= other.ttw__first
        )

    def __contains__(self, other: IPv4Address | IPv6Address | IPv4Interface | IPv6Interface) -> bool:
        words, bits = address_side(other)
        return bits == self.ttw__bits and cleared(words, bits - self.ttw__prefix) == self.ttw__first

    @property
    def version(self) -> int:
        return ip_version(self.ttw__bits)

    @property
    def max_prefixlen(self) -> int:
        return self.ttw__bits

    @property
    def prefixlen(self) -> int:
        return self.ttw__prefix

    @property
    def num_addresses(self) -> int:
        if self.ttw__bits - self.ttw__prefix > 62:
            raise OverflowError(f"the number of addresses in {self!s} does not fit in the 64 bits of an int")
        return 1 << (self.ttw__bits - self.ttw__prefix)

    @property
    def compressed(self) -> str:
        return str(self)

    @property
    def exploded(self) -> str:
        if self.ttw__bits == 32:
            return str(self)
        return f"{long_text(v6_words(self.ttw__start_text()))}/{self.ttw__prefix}"

    @property
    def reverse_pointer(self) -> str:
        return pointer_v4(str(self)) if self.ttw__bits == 32 else pointer_v6(self.exploded)

    @property
    def with_prefixlen(self) -> str:
        return str(self)

    @property
    def with_netmask(self) -> str:
        return (
            f"{self.ttw__start_text()}/{address_text(net_mask(self.ttw__bits, self.ttw__prefix), self.ttw__bits, None)}"
        )

    @property
    def with_hostmask(self) -> str:
        mask = address_text(low_ones(self.ttw__bits - self.ttw__prefix), self.ttw__bits, None)
        return f"{self.ttw__start_text()}/{mask}"

    @property
    def is_multicast(self) -> bool:
        return multicast(self.ttw__first, self.ttw__bits) and multicast(self.ttw__last(), self.ttw__bits)

    @property
    def is_reserved(self) -> bool:
        return reserved(self.ttw__first, self.ttw__bits) and reserved(self.ttw__last(), self.ttw__bits)

    @property
    def is_link_local(self) -> bool:
        return link_local(self.ttw__first, self.ttw__bits) and link_local(self.ttw__last(), self.ttw__bits)

    @property
    def is_private(self) -> bool:
        return private_block(self.ttw__first, self.ttw__last(), self.ttw__bits)

    @property
    def is_global(self) -> bool:
        if self.ttw__bits == 32 and carrier(self.ttw__first) and carrier(self.ttw__last()):
            return False
        return not private_block(self.ttw__first, self.ttw__last(), self.ttw__bits)

    @property
    def is_unspecified(self) -> bool:
        return unspecified(self.ttw__first, self.ttw__bits) and unspecified(self.ttw__last(), self.ttw__bits)

    @property
    def is_loopback(self) -> bool:
        return loopback(self.ttw__first, self.ttw__bits) and loopback(self.ttw__last(), self.ttw__bits)

    def ttw__nth(self, n: int) -> Words:
        first, last = self.ttw__first, self.ttw__last()
        over, words = plus(first, n) if n >= 0 else plus(last, n + 1)
        if over != 0 or words > last or words < first:
            raise IndexError("address out of range")
        return words

    def overlaps(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        free = self.ttw__bits - min(self.ttw__prefix, prefix)
        return bits == self.ttw__bits and cleared(self.ttw__first, free) == cleared(first, free)

    def subnet_of(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        if bits != self.ttw__bits:
            raise TypeError(f"{self!s} and {other} are not of the same version")
        return prefix <= self.ttw__prefix and cleared(self.ttw__first, bits - prefix) == first

    def supernet_of(self, other: IPv4Network | IPv6Network) -> bool:
        first, prefix, bits = network_side(other)
        if bits != self.ttw__bits:
            raise TypeError(f"{other} and {self!s} are not of the same version")
        return self.ttw__prefix <= prefix and cleared(first, bits - self.ttw__prefix) == self.ttw__first

    def compare_networks(self, other: IPv4Network | IPv6Network) -> int:
        first, prefix, bits = network_side(other)
        if bits != self.ttw__bits:
            raise TypeError(f"{self!s} and {other} are not of the same type")
        if self.ttw__first == first and self.ttw__prefix == prefix:
            return 0
        return -1 if (self.ttw__first, self.ttw__prefix) < (first, prefix) else 1

    def ttw__longer(self, prefixlen_diff: int, new_prefix: int | None) -> int:
        if self.ttw__prefix == self.ttw__bits:
            return self.ttw__bits
        more = prefixlen_diff
        if new_prefix is not None:
            if new_prefix < self.ttw__prefix:
                raise ValueError("new prefix must be longer")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            more = new_prefix - self.ttw__prefix
        if more < 0:
            raise ValueError("prefix length diff must be > 0")
        if self.ttw__prefix + more > self.ttw__bits:
            raise ValueError(f"prefix length diff {self.ttw__prefix + more} is invalid for netblock {self!s}")
        return self.ttw__prefix + more

    def ttw__shorter(self, prefixlen_diff: int, new_prefix: int | None) -> int:
        if self.ttw__prefix == 0:
            return 0
        less = prefixlen_diff
        if new_prefix is not None:
            if new_prefix > self.ttw__prefix:
                raise ValueError("new prefix must be shorter")
            if prefixlen_diff != 1:
                raise ValueError("cannot set prefixlen_diff and new_prefix")
            less = self.ttw__prefix - new_prefix
        if less > self.ttw__prefix:
            raise ValueError(f"current prefixlen is {self.ttw__prefix}, cannot have a prefixlen_diff of {less}")
        if less < 0:
            raise ValueError("negative shift count")
        return self.ttw__prefix - less

    def ttw__left_without(self, other: IPv4Network | IPv6Network) -> list[Block]:
        first, prefix, bits = network_side(other)
        if bits != self.ttw__bits:
            raise TypeError(f"{self!s} and {other} are not of the same version")
        if prefix < self.ttw__prefix or cleared(first, bits - self.ttw__prefix) != self.ttw__first:
            raise ValueError(f"{other} not contained in {self!s}")
        out: list[Block] = []
        for length in range(self.ttw__prefix + 1, prefix + 1):
            free = bits - length
            out.append((crossed(cleared(first, free), crossed(low_ones(free + 1), low_ones(free))), length))
        return out


class IPv4Network(BaseNetwork):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        strict: bool = True,
        *,
        ttw__made: tuple[Words, int, str | None] | None = None,
    ) -> None:
        first, prefix, _ = network_given(address, strict, 32, ttw__made)
        super().__init__(first, 32, prefix, None)

    def __repr__(self) -> str:
        return f"IPv4Network({str(self)!r})"

    def ttw__hash_value(self) -> int:
        return hash((self.ttw__first[3], net_mask(32, self.ttw__prefix)[3]))

    def __getitem__(self, n: int) -> IPv4Address:
        return IPv4Address(0, ttw__words=self.ttw__nth(n))

    def __iter__(self) -> Iterator[IPv4Address]:
        for words in starts(self.ttw__first, self.ttw__last(), 0):
            yield IPv4Address(0, ttw__words=words)

    @property
    def network_address(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=self.ttw__first)

    @property
    def broadcast_address(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=self.ttw__last())

    @property
    def netmask(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=net_mask(32, self.ttw__prefix))

    @property
    def hostmask(self) -> IPv4Address:
        return IPv4Address(0, ttw__words=low_ones(32 - self.ttw__prefix))

    def hosts(self) -> Iterator[IPv4Address]:
        first, last = host_range(self.ttw__first, self.ttw__last(), 32)
        for words in starts(first, last, 0):
            yield IPv4Address(0, ttw__words=words)

    def subnets(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> Iterator[IPv4Network]:
        prefix = self.ttw__longer(prefixlen_diff, new_prefix)
        for first in starts(self.ttw__first, self.ttw__last(), 32 - prefix):
            yield IPv4Network(0, ttw__made=(first, prefix, None))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> IPv4Network:
        prefix = self.ttw__shorter(prefixlen_diff, new_prefix)
        return IPv4Network(0, ttw__made=(cleared(self.ttw__first, 32 - prefix), prefix, None))

    def address_exclude(self, other: IPv4Network | IPv6Network) -> Iterator[IPv4Network]:
        for first, prefix in self.ttw__left_without(other):
            yield IPv4Network(0, ttw__made=(first, prefix, None))


class IPv6Network(BaseNetwork):
    def __init__(
        self,
        address: int | str | bytes | tuple[int | str | bytes, int | str],
        strict: bool = True,
        *,
        ttw__made: tuple[Words, int, str | None] | None = None,
    ) -> None:
        first, prefix, zone = network_given(address, strict, 128, ttw__made)
        super().__init__(first, 128, prefix, zone)

    def __repr__(self) -> str:
        return f"IPv6Network({str(self)!r})"

    def ttw__hash_value(self) -> int:
        return hash((reduced(self.ttw__first), reduced(net_mask(128, self.ttw__prefix))))

    def __getitem__(self, n: int) -> IPv6Address:
        return IPv6Address(0, ttw__words=self.ttw__nth(n))

    def __iter__(self) -> Iterator[IPv6Address]:
        for words in starts(self.ttw__first, self.ttw__last(), 0):
            yield IPv6Address(0, ttw__words=words)

    @property
    def network_address(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=self.ttw__first, ttw__scope=self.ttw__scope)

    @property
    def broadcast_address(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=self.ttw__last())

    @property
    def netmask(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=net_mask(128, self.ttw__prefix))

    @property
    def hostmask(self) -> IPv6Address:
        return IPv6Address(0, ttw__words=low_ones(128 - self.ttw__prefix))

    @property
    def is_site_local(self) -> bool:
        return site_local(self.ttw__first) and site_local(self.ttw__last())

    def hosts(self) -> Iterator[IPv6Address]:
        first, last = host_range(self.ttw__first, self.ttw__last(), 128)
        zone = self.ttw__scope if self.ttw__prefix == 128 else None
        for words in starts(first, last, 0):
            yield IPv6Address(0, ttw__words=words, ttw__scope=zone)

    def subnets(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> Iterator[IPv6Network]:
        prefix = self.ttw__longer(prefixlen_diff, new_prefix)
        zone = self.ttw__scope if self.ttw__prefix == 128 else None
        for first in starts(self.ttw__first, self.ttw__last(), 128 - prefix):
            yield IPv6Network(0, ttw__made=(first, prefix, zone))

    def supernet(self, prefixlen_diff: int = 1, new_prefix: int | None = None) -> IPv6Network:
        prefix = self.ttw__shorter(prefixlen_diff, new_prefix)
        zone = self.ttw__scope if self.ttw__prefix == 0 else None
        return IPv6Network(0, ttw__made=(cleared(self.ttw__first, 128 - prefix), prefix, zone))

    def address_exclude(self, other: IPv4Network | IPv6Network) -> Iterator[IPv6Network]:
        for first, prefix in self.ttw__left_without(other):
            yield IPv6Network(0, ttw__made=(first, prefix, None))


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
    for words, prefix in blocks_between(first.ttw__words, last.ttw__words, 32):
        yield IPv4Network(0, ttw__made=(words, prefix, None))


def summarize_address_range__v6(first: IPv6Address, last: IPv6Address) -> Iterator[IPv6Network]:
    if first > last:
        raise ValueError("last IP address must be greater than first")
    for words, prefix in blocks_between(first.ttw__words, last.ttw__words, 128):
        yield IPv6Network(0, ttw__made=(words, prefix, None))


def collapse_addresses(addresses: list[IPv4Network]) -> Iterator[IPv4Network]:
    for words, prefix in collapsed([(network.ttw__first, network.ttw__prefix) for network in addresses], 32):
        yield IPv4Network(0, ttw__made=(words, prefix, None))


def collapse_addresses__v6(addresses: list[IPv6Network]) -> Iterator[IPv6Network]:
    for words, prefix in collapsed([(network.ttw__first, network.ttw__prefix) for network in addresses], 128):
        yield IPv6Network(0, ttw__made=(words, prefix, None))


def collapse_addresses__v4_addresses(addresses: list[IPv4Address]) -> Iterator[IPv4Network]:
    for words, prefix in collapsed([(address.ttw__words, 32) for address in addresses], 32):
        yield IPv4Network(0, ttw__made=(words, prefix, None))


def collapse_addresses__v6_addresses(addresses: list[IPv6Address]) -> Iterator[IPv6Network]:
    for words, prefix in collapsed([(address.ttw__words, 128) for address in addresses], 128):
        yield IPv6Network(0, ttw__made=(words, prefix, None))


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
