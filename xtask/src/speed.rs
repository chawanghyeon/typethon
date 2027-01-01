use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::Instant;

use crate::limits::Limits;
use crate::workspace::Problem;
use crate::{Failure, times};

const ROUNDS: usize = 5;
const FUNCTIONS: usize = 100;
const EDITED: [&str; 3] = ["diagnostics", "check", "codegen"];
const MOST_KILOBYTES: u64 = 3 << 20;

fn done(command: &mut Command) -> Result<f64, Failure> {
    let start = Instant::now();
    let ended = command.output()?;
    if ended.status.success() {
        return Ok(start.elapsed().as_secs_f64());
    }
    let told = String::from_utf8_lossy(&ended.stdout).into_owned() + &String::from_utf8_lossy(&ended.stderr);
    Err(Failure::new(format!("{command:?} fails\n{told}")))
}

fn middle(mut each: impl FnMut(usize) -> Result<f64, Failure>) -> Result<f64, Failure> {
    let mut found = (0..ROUNDS).map(&mut each).collect::<Result<Vec<f64>, _>>()?;
    found.sort_by(f64::total_cmp);
    Ok(found[ROUNDS / 2])
}

fn stamp() -> String {
    let now = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH);
    now.map_or_else(|_| "0".to_owned(), |now| now.as_micros().to_string())
}

struct Speed {
    folder: PathBuf,
    typethon: PathBuf,
}

impl Speed {
    fn build_small(&self) -> Result<f64, Failure> {
        let file = self.folder.join("small.py");
        middle(|_| {
            fs::write(&file, format!("if __name__ == \"__main__\":\n    print({})\n", stamp()))?;
            done(Command::new(&self.typethon).arg("build").arg(&file))
        })
    }

    fn long(&self, first: &str) -> Result<PathBuf, Failure> {
        let file = self.folder.join("long.py");
        let mut text = String::new();
        for at in 0..FUNCTIONS {
            let start = if at == 0 { first.to_owned() } else { at.to_string() };
            text.push_str(&format!(
                "def step{at}(n: int, rate: float) -> int:\n    total = {start}\n    for i in range(n):\n        \
                 if i % 3 == 0 and total < 1000:\n            total += i * 2\n        else:\n            \
                 total -= round(rate * i)\n    return total\n\n\n"
            ));
        }
        text.push_str("if __name__ == \"__main__\":\n");
        for at in 0..FUNCTIONS {
            text.push_str(&format!("    print(step{at}(3, 1.5))\n"));
        }
        fs::write(&file, text)?;
        Ok(file)
    }

    fn check_lines(&self) -> Result<f64, Failure> {
        let file = self.long("0")?;
        middle(|_| done(Command::new(&self.typethon).arg("check").arg(&file)))
    }

    fn build_again(&self) -> Result<f64, Failure> {
        done(Command::new(&self.typethon).arg("build").arg(self.long("0")?))?;
        middle(|_| done(Command::new(&self.typethon).arg("build").arg(self.long(&stamp())?)))
    }
}

fn compiler_again(root: &Path, name: &str) -> Result<f64, Failure> {
    let path = root.join(format!("compiler/{name}/src/lib.rs"));
    let kept = fs::read_to_string(&path)?;
    fs::write(&path, format!("{kept}\nconst _: u128 = {};\n", stamp()))?;
    let mut cargo = Command::new("cargo");
    cargo.args(["build", "--package", "cli", "--package", "sys"]).current_dir(root);
    cargo.env("CARGO_TARGET_DIR", root.join("target"));
    let took = done(&mut cargo);
    fs::write(&path, kept)?;
    took
}

fn all_tests(root: &Path) -> Result<f64, Failure> {
    let cache = root.join("target/xtask/fresh");
    for folder in ["fresh", "run", "modules", "passed"] {
        let _ = fs::remove_dir_all(root.join("target/xtask").join(folder));
    }
    let took = done(Command::new(std::env::current_exe()?).arg("tests").env("TYPETHON_CACHE", &cache))?;
    fs::remove_dir_all(cache)?;
    Ok(took)
}

fn kept_kilobytes(root: &Path) -> Result<u64, Failure> {
    let mut size = 0;
    let home = std::env::var_os("HOME").map(PathBuf::from).unwrap_or_default();
    for folder in [root.join("target"), home.join(".cache/typethon")] {
        let told = Command::new("du").arg("-sk").arg(folder).output()?.stdout;
        let told = String::from_utf8_lossy(&told).into_owned();
        size += told.split_whitespace().next().and_then(|n| n.parse::<u64>().ok()).unwrap_or(0);
    }
    Ok(size)
}

pub(crate) fn problems(root: &Path, limits: &Limits) -> Result<Vec<Problem>, Failure> {
    let folder = root.join("target/xtask/speed");
    fs::create_dir_all(&folder)?;
    let speed = Speed { folder, typethon: root.join("target/debug/typethon") };
    let mut again = 0.0_f64;
    for name in EDITED {
        again = again.max(compiler_again(root, name)?);
    }
    let measured = [
        ("compiler_again", again),
        ("build_small", speed.build_small()?),
        ("check_1000_lines", speed.check_lines()?),
        ("build_again", speed.build_again()?),
        ("all_tests", all_tests(root)?),
    ];
    let mut found = Vec::new();
    for (name, seconds) in measured {
        println!("{name:18} {seconds:6.3} s");
        found.extend(times::over(root, limits, name, seconds)?);
    }
    let size = kept_kilobytes(root)?;
    println!("{:18} {:6} MB", "build and cache", size >> 10);
    if size > MOST_KILOBYTES {
        found.push(Problem::new("target", 1, "size", format!("{} MB kept, at most 3072", size >> 10)));
    }
    Ok(found)
}
