fn make_rows(n: i64, mut seed: i64) -> String {
    let names = ["alpha", "beta", "gamma", "delta", "omega"];
    let mut rows: Vec<String> = Vec::new();
    for _ in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let name = names[(seed % names.len() as i64) as usize];
        let (count, extra) = (seed % 1000, seed / 1000 % 500);
        rows.push(format!("  {}{} , {},{} , in  stock at {} ", name, seed % 89, count, extra, name));
    }
    rows.join("\n")
}

fn clean(text: &str) -> String {
    let mut rows: Vec<String> = Vec::new();
    for line in text.split('\n') {
        let fields: Vec<&str> = line.split(',').map(|field| field.trim()).collect();
        let total = fields[1].parse::<i64>().unwrap() + fields[2].parse::<i64>().unwrap();
        let note = fields[3].split_whitespace().collect::<Vec<&str>>().join("-");
        rows.push([fields[0], &total.to_string(), &note].join(";"));
    }
    rows.join("\n")
}

fn main() {
    let n_rows = 10000;
    let cleaned = clean(&make_rows(n_rows, 42));
    let mut total = 0;
    for line in cleaned.split('\n') {
        let parts: Vec<&str> = line.split(';').collect();
        total += parts[1].parse::<i64>().unwrap();
    }
    println!("{} {}", cleaned.len(), total);
    println!("{}", &cleaned[..30]);
}
