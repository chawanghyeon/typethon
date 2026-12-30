import ast
import ipaddress

from typethon.middle.library import Forms, Library, Picked, Variant, defined_in, internal_name
from typethon.middle.types import ClassRules, ClassT, ListT, Type

MODULE = "ipaddress"
CLASSES = ("IPv4Address", "IPv6Address", "IPv4Interface", "IPv6Interface", "IPv4Network", "IPv6Network")
SUMMARIZE, COLLAPSE = "summarize_address_range", "collapse_addresses"


def made(name: str) -> ClassT:
    return ClassT(internal_name(MODULE, name))


TAKING: dict[str, tuple[str, dict[str, Type]]] = {
    SUMMARIZE: ("first", {f"{SUMMARIZE}__v6": made("IPv6Address")}),
    COLLAPSE: (
        "addresses",
        {
            f"{COLLAPSE}__v6": ListT(made("IPv6Network")),
            f"{COLLAPSE}__v4_addresses": ListT(made("IPv4Address")),
            f"{COLLAPSE}__v6_addresses": ListT(made("IPv6Address")),
        },
    ),
}


class IpaddressForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        _, others = TAKING.get(name, ("", {}))
        for other in others:
            self.program.internal((MODULE, other), name)
            self.program.definition(node.func, (MODULE, other))
        return None


def binary(network: ipaddress.IPv4Network | ipaddress.IPv6Network) -> str:
    return format(int(network.network_address), f"0{network.max_prefixlen}b")[: network.prefixlen]


def blocks(constants: str, name: str) -> str:
    return " ".join(map(binary, vars(vars(ipaddress)[constants]).get(name, ())))


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    steady=("scope_id", "ipv4_mapped", "sixtofour", "teredo"),
    host={
        "PRIVATE_4": blocks("_IPv4Constants", "_private_networks"),
        "SHARED_4": blocks("_IPv4Constants", "_private_networks_exceptions"),
        "PRIVATE_6": blocks("_IPv6Constants", "_private_networks"),
        "SHARED_6": blocks("_IPv6Constants", "_private_networks_exceptions"),
        "RESERVED_6": blocks("_IPv6Constants", "_reserved_networks"),
        "SEES_UNSPECIFIED": int(ipaddress.IPv4Interface("0.0.0.0/32").is_unspecified),
    },
    variants={
        internal_name(MODULE, name): tuple(
            Variant(internal_name(MODULE, other), 0, parameter, Picked.TYPE, (taken,))
            for other, taken in others.items()
        )
        for name, (parameter, others) in TAKING.items()
    },
    class_rules={internal_name(MODULE, name): ClassRules(handle=True, key="$hash_value") for name in CLASSES},
    forms=IpaddressForms,
)
