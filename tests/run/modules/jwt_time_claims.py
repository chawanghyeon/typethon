from datetime import UTC, datetime, timedelta, timezone
from typing import Any

import jwt

KEY = "a-secret-key-that-is-long-enough-for-hs256"


def reward(level: int) -> int:
    return level * 150


def token_of(data: dict[str, Any], wait: timedelta) -> str:
    to_encode = data.copy()
    expire = datetime(2100, 1, 1, tzinfo=UTC) + wait
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, KEY, algorithm="HS256")


def main() -> None:
    stats: dict[str, int] = {"hp": 30, "exp": reward(2)}
    stats["exp"] = stats["exp"] + reward(1)
    print(stats, stats["exp"] // 100)
    titles: dict[str, str] = {"hp": "health", "exp": "experience".title()}
    print(titles)
    ends: dict[str, datetime] = {"exp": datetime(2030, 1, 2) + timedelta(days=1)}
    print(ends["exp"] > datetime(2030, 1, 2), ends)

    korea = timezone(timedelta(hours=9))
    claims: dict[str, Any] = {"sub": "ann", "exp": datetime(2100, 1, 1, tzinfo=UTC)}
    claims["nbf"] = datetime(2020, 2, 29, 8, 30, 59, 999999, tzinfo=korea)
    claims["iat"] = datetime(1969, 12, 31, 23, 59, 58) - timedelta(microseconds=1)
    token = jwt.encode(claims, KEY, algorithm="HS256")
    print(claims["exp"])
    print(claims)
    later: dict[str, Any] = {"exp": claims.get("exp"), "nbf": claims["nbf"], "iat": None}
    print(later)
    until: datetime = claims["exp"]
    print(until.year)
    print(jwt.decode(token, KEY, algorithms=["HS256"], options={"verify_iat": False}))
    print(jwt.decode(token_of({"sub": "bob"}, timedelta(minutes=5)), KEY, algorithms=["HS256"]))
    print(jwt.decode(jwt.encode({"exp": reward(10**8)}, KEY), KEY, algorithms=["HS256"]))


if __name__ == "__main__":
    main()
