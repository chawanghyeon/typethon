MARKER = b"\r\n"


def make_stream(n: int, seed: int) -> bytes:
    records: list[bytes] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        name = f"sensor-{seed % 5000}".encode()
        reading = seed // 3 % 100000
        records.append(bytes([len(name)]) + name + reading.to_bytes(4, "big") + MARKER)
    return b"".join(records)


def read_records(data: bytes) -> tuple[int, int, bytes]:
    count = 0
    total = 0
    last_name = b""
    at = 0
    while at < len(data):
        start = at + 1
        end = start + data[at]
        name = data[start:end]
        if name > last_name:
            last_name = name
        total += int.from_bytes(data[end : end + 4], "big")
        count += 1
        at = end + 4 + len(MARKER)
    return count, total, last_name


def count_matches(data: bytes, wanted: bytes) -> int:
    count = 0
    at = data.find(wanted)
    while at != -1:
        count += 1
        at = data.find(wanted, at + len(wanted))
    return count


def make_table() -> list[int]:
    table: list[int] = []
    for i in range(256):
        value = i
        for _ in range(8):
            if value & 1 == 1:
                value = (value >> 1) ^ 0xEDB88320
            else:
                value >>= 1
        table.append(value)
    return table


def checksum(data: bytes, table: list[int]) -> int:
    crc = 0xFFFFFFFF
    for byte in data:
        crc = table[(crc ^ byte) & 0xFF] ^ (crc >> 8)
    return crc ^ 0xFFFFFFFF


def main() -> None:
    n_records = 10000
    data = make_stream(n_records, 3)
    count, total, last_name = read_records(data)
    print(len(data), count, total, last_name.decode())
    print(count_matches(data, MARKER), count_matches(data, b"-42"), checksum(data, make_table()))


if __name__ == "__main__":
    main()
