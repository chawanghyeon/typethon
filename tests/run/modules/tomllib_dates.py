from tomllib import loads

DOCUMENT = """
d = 1979-05-27
dt1 = 1979-05-27T07:32:00Z
dt2 = 1979-05-27 00:32:00-07:00
dt3 = 1979-05-27T00:32:00.999999
dt4 = 1979-05-27t07:32:00.123456789+05:30
dt5 = 1979-05-27T07:32:00-00:00
t1 = 07:32:00
t2 = 07:32:00.500
t3 = 00:00:00.000
leap = 2024-02-29
days = [1979-05-27, 07:32:00]
"""


def main() -> None:
    data = loads(DOCUMENT)
    print(data["d"], data["dt1"], data["dt2"], data["dt3"])
    print(data["dt4"], data["dt5"], data["t1"], data["t2"], data["t3"], data["leap"])
    print(data["days"][0], data["days"][1], len(data["days"]))


if __name__ == "__main__":
    main()
