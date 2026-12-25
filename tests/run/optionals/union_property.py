import ipaddress
from dataclasses import dataclass


@dataclass
class A:
    n: int

    @property
    def twice(self) -> int:
        return self.n * 2


@dataclass
class B:
    n: int
    s: str

    @property
    def twice(self) -> int:
        return self.n * 3


def pick(x: A | B) -> int:
    return x.twice + x.n


def loop(host: str) -> bool:
    return ipaddress.ip_address(host).is_loopback


def rev(host: str) -> str:
    addr = ipaddress.ip_address(host)
    return f"{addr.version} {addr.reverse_pointer} {ipaddress.ip_network(host).num_addresses}"


def made(k: int) -> A | B:
    return A(k) if k else B(k, "z")


def main() -> None:
    print(pick(A(1)), pick(B(1, "s")), loop("127.0.0.1"), loop("::1"), loop("8.8.8.8"))
    print(rev("127.0.0.1"), rev("::1"), made(0).twice, made(3).twice, made(4).n)


if __name__ == "__main__":
    main()
