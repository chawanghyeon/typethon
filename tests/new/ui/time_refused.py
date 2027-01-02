from time import clock_gettime, struct_time
import time


def main() -> None:
    t = time.gmtime(0)
    t.tm_year = 3
    print(t.fields, time.sleep("a"))


if __name__ == "__main__":
    main()
