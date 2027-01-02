import csv
import io


def read_too_early() -> None:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["a"])
    print(out.getvalue())
    writer.writerow(["b"])


def kept_in_a_list() -> None:
    out = io.StringIO()
    writers = [csv.writer(out)]
    writers[0].writerow(["a"])


def main() -> None:
    read_too_early()
    kept_in_a_list()


if __name__ == "__main__":
    main()
