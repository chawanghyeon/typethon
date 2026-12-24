const MARKER: &[u8; 2] = b"\r\n";

fn make_stream(n: i64, mut seed: i64) -> Vec<u8> {
    let mut records: Vec<Vec<u8>> = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let name = format!("sensor-{}", seed % 5000).into_bytes();
        let reading = (seed / 3 % 100000) as u32;
        records.push([&[name.len() as u8][..], &name, &reading.to_be_bytes(), MARKER].concat());
    }
    records.concat()
}

fn read_records(data: &[u8]) -> (i64, i64, Vec<u8>) {
    let mut count = 0;
    let mut total = 0;
    let mut last_name: &[u8] = b"";
    let mut at = 0;
    while at < data.len() {
        let start = at + 1;
        let end = start + data[at] as usize;
        let name = &data[start..end];
        if name > last_name {
            last_name = name;
        }
        total += i64::from(u32::from_be_bytes(data[end..end + 4].try_into().unwrap()));
        count += 1;
        at = end + 4 + MARKER.len();
    }
    (count, total, last_name.to_vec())
}

fn count_matches(data: &[u8], wanted: &[u8]) -> usize {
    memchr::memmem::find_iter(data, wanted).count()
}

fn make_table() -> Vec<u32> {
    let mut table = Vec::new();
    for i in 0..256 {
        let mut value: u32 = i;
        for _ in 0..8 {
            if value & 1 == 1 {
                value = (value >> 1) ^ 0xEDB88320;
            } else {
                value >>= 1;
            }
        }
        table.push(value);
    }
    table
}

fn checksum(data: &[u8], table: &[u32]) -> u32 {
    let mut crc: u32 = 0xFFFFFFFF;
    for &byte in data {
        crc = table[((crc ^ u32::from(byte)) & 0xFF) as usize] ^ (crc >> 8);
    }
    crc ^ 0xFFFFFFFF
}

fn main() {
    let n_records = 10000;
    let data = make_stream(n_records, 3);
    let (count, total, last_name) = read_records(&data);
    println!("{} {} {} {}", data.len(), count, total, String::from_utf8(last_name).unwrap());
    let markers = count_matches(&data, MARKER);
    println!("{} {} {}", markers, count_matches(&data, b"-42"), checksum(&data, &make_table()));
}
