fn make_lines(n: i64, mut seed: i64) -> Vec<String> {
    let vocab: Vec<&str> = "error warning request user server timeout connection closed opened from the log file"
        .split_whitespace()
        .collect();
    let mut lines = Vec::new();
    for _ in 0..n {
        let mut words = Vec::new();
        for _ in 0..8 {
            seed = (seed * 1103515245 + 12345) % 2147483648;
            words.push(vocab[(seed / 65536) as usize % vocab.len()]);
        }
        lines.push(format!("  {} \t", words.join(" ")));
    }
    lines
}

fn clean(lines: &[String]) -> Vec<String> {
    lines.iter().map(|line| line.trim().to_string()).collect()
}

fn main() {
    let n_lines = 10000;
    let lines = clean(&make_lines(n_lines, 42));
    let mut errors = 0;
    let mut positions = 0;
    let mut pairs = 0;
    let mut clients = 0;
    let mut letters = 0;
    let mut longest = String::new();
    for line in &lines {
        if line.starts_with("error") {
            errors += 1;
        }
        positions += line.find("timeout").map_or(-1, |position| position as i64);
        pairs += line.matches("on").count();
        let renamed = line.replace("server", "client machine");
        let shout = renamed.to_uppercase();
        clients += shout.matches("CLIENT").count();
        let quiet = shout.to_lowercase();
        letters += quiet.matches('c').count();
        if quiet.len() > longest.len() {
            longest = quiet;
        }
    }
    println!("{} {} {} {} {}", errors, positions, pairs, clients, letters);
    println!("{}", longest);
}
