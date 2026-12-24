use std::fs::{self, File};
use std::io::{BufRead, BufReader, BufWriter, Write};
use std::path::Path;

fn write_log(path: &Path, n: i64, mut seed: i64) {
    let levels = ["info", "debug", "error", "info", "warning"];
    let mut out = BufWriter::new(File::create(path).unwrap());
    for i in 0..n {
        seed = (seed * 1103515245 + 12345) % 2147483648;
        let level = levels[(seed % levels.len() as i64) as usize];
        writeln!(out, "{} {} request {} done", level, seed % 5003, i).unwrap();
    }
    out.flush().unwrap();
}

fn error_total(path: &Path) -> i64 {
    let mut total = 0;
    for line in BufReader::new(File::open(path).unwrap()).lines() {
        let line = line.unwrap();
        if line.starts_with("error") {
            let words: Vec<&str> = line.split_whitespace().collect();
            total += words[1].parse::<i64>().unwrap();
        }
    }
    total
}

fn main() {
    let n_lines = 30000;
    let folder = std::env::temp_dir().join(format!("file_read_{}", std::process::id()));
    fs::create_dir(&folder).unwrap();
    let path = folder.join("requests.log");
    write_log(&path, n_lines, 42);
    println!("{}", error_total(&path));
    let text = fs::read_to_string(&path).unwrap();
    println!("{} {} {}", text.len(), text.matches('\n').count(), text.matches("warning").count());
    fs::remove_dir_all(&folder).unwrap();
}
