def main() -> None:
    unit = 3; scaled = lambda n: n * unit; print(scaled(4))
    if unit > 2: raised = lambda n: n + unit; print(raised(1))
    print("end")


if __name__ == "__main__":
    main()
