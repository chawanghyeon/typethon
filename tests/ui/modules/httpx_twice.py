import httpx
import httpx2


def main() -> None:
    print(httpx.get("http://localhost/").status_code)
    print(httpx2.get("http://localhost/").status_code)


if __name__ == "__main__":
    main()
