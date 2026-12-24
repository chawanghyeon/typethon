use regex::Regex;

fn make_text(n: i64, mut seed: i64) -> String {
    let names = ["alpha", "beta", "gamma", "delta", "omega"];
    let mut records: Vec<String> = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let name = names[(seed % names.len() as i64) as usize];
        let year = 1990 + seed % 37;
        let (month, day) = (seed / 37 % 12 + 1, seed / 444 % 28 + 1);
        records.push(format!("{}{};  {}-{:02}-{:02}", name, seed % 101, year, month, day));
    }
    records.join(",   ")
}

fn checksum(pieces: &[&str]) -> i64 {
    let mut total = 0;
    for piece in pieces {
        total = (total * 31 + piece.len() as i64) % 1000000007;
    }
    total
}

fn main() {
    let n_records = 10000;
    let text = make_text(n_records, 42);
    let date = Regex::new(r"(\d{4})-(\d{2})-(\d{2})").unwrap();
    let spaces = Regex::new(r"\s+").unwrap();
    let separator = Regex::new(r"[;,] ?").unwrap();
    let swapped = date.replace_all(&text, "$3/$2/$1");
    let tidy = spaces.replace_all(&swapped, " ");
    let pieces: Vec<&str> = separator.split(&tidy).collect();
    println!("{} {} {}", text.len(), swapped.len(), tidy.len());
    println!("{} {} {} {}", pieces.len(), checksum(&pieces), pieces[0], pieces[1]);
}
