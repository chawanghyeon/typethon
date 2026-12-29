from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shop.cart import Cart


class Line:
    def __init__(self, name: str, price: int) -> None:
        self.name: str = name
        self.price: int = price

    def told(self, cart: Cart) -> str:
        return f"{self.name} x {cart.count}"

    def asked(self, cart) -> str:
        return f"{self.name}? {cart.count}"
