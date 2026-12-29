from typing import Any

from typethon import inout


def warn(budget: inout[dict[str, Any]], percent: float) -> None:
    half = budget.get("half", "no")
    most = budget.get("most", "no")
    if percent >= 50 and half == "no":
        budget["half"] = "yes"
    if percent >= 80 and most == "no":
        budget["most"] = "yes"


if __name__ == "__main__":
    stored: dict[str, Any] = {"limit": 3}
    warn(stored, 60.0)
    warn(stored, 90.0)
    print(stored)
