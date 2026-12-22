from datetime import time
from zoneinfo import ZoneInfo


def main() -> None:
    print(time(12, 0, tzinfo=ZoneInfo("Asia/Seoul")))


if __name__ == "__main__":
    main()
