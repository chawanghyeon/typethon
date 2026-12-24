fn make_lines(n: i64, mut seed: i64) -> Vec<String> {
    let mut lines: Vec<String> = Vec::new();
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let amount = seed % 1000000;
        let change = seed / 11 % 2001 - 1000;
        let price = amount as f64 / 100.0;
        let weight = 1.0 + amount as f64 / 7.0;
        lines.push(format!("{:05} {:05} {} {:.2} {:?}", i, change, amount, price, weight));
    }
    lines
}

fn checksum(lines: &[String]) -> i64 {
    let mut total = 0;
    for (i, line) in lines.iter().enumerate() {
        total = (total * 31 + line.as_bytes()[i % line.len()] as i64) % 1000000007;
    }
    total
}

fn main() {
    let n_lines = 20000;
    let lines = make_lines(n_lines, 42);
    let text = lines.join("\n");
    println!("{} {}", text.len(), checksum(&lines));
    println!("{}", lines[1]);
}
