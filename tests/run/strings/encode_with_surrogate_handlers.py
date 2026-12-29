def main() -> None:
    print("é한".encode("utf-8", "surrogateescape"), "ab".encode("ascii", errors="surrogateescape"))
    try:
        print("é한".encode("latin-1", "surrogateescape"))
    except UnicodeEncodeError as e:
        print(e)
    try:
        print("é".encode("ascii", "surrogatepass"))
    except UnicodeEncodeError as e:
        print(e)


if __name__ == "__main__":
    main()
