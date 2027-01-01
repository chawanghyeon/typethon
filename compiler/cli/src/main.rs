use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

use driver::{Applies, Home, Kind, build, checked, mended};

const USAGE: &str = "usage: typethon check FILE [--module] [--fix [--unsafe-fixes]] [--json]
       typethon build FILE [--module] [-o OUT]
       typethon run FILE
";

struct Asked {
    command: String,
    file: PathBuf,
    out: Option<PathBuf>,
    kind: Kind,
    mends: Option<Applies>,
    is_json: bool,
}

fn asked() -> Option<Asked> {
    let mut words = std::env::args().skip(1);
    let command = words.next()?;
    let (kind, mends) = (Kind::Program, None);
    let mut found = Asked { command, file: PathBuf::new(), out: None, kind, mends, is_json: false };
    while let Some(word) = words.next() {
        match word.as_str() {
            "--module" => found.kind = Kind::Module,
            "--json" => found.is_json = true,
            "--fix" => found.mends = found.mends.or(Some(Applies::Safe)),
            "--unsafe-fixes" => found.mends = Some(Applies::Unsafe),
            "-o" => found.out = Some(PathBuf::from(words.next()?)),
            _ if word.starts_with('-') || !found.file.as_os_str().is_empty() => return None,
            _ => found.file = PathBuf::from(word),
        }
    }
    let known = matches!(found.command.as_str(), "check" | "build" | "run");
    (known && !found.file.as_os_str().is_empty()).then_some(found)
}

fn told(text: &str) {
    let _ = std::io::stderr().write_all(text.as_bytes());
}

fn mend(home: &Home, asked: &Asked, (shown, text): (&str, String)) -> Result<String, String> {
    let Some(most) = asked.mends.filter(|_| asked.command == "check") else {
        return Ok(text);
    };
    let (fixed, count) = mended(home, (shown, &text), asked.kind, most);
    if count > 0 {
        std::fs::write(&asked.file, &fixed).map_err(|e| format!("cannot write {shown}: {e}\n"))?;
        told(&format!("fixed {count} error{} in {shown}\n", if count == 1 { "" } else { "s" }));
    }
    Ok(fixed)
}

fn done(asked: &Asked) -> Result<ExitCode, String> {
    let shown = asked.file.display().to_string();
    let text = std::fs::read_to_string(&asked.file).map_err(|e| format!("cannot read {shown}: {e}\n"))?;
    let home = Home::find().map_err(|e| format!("{e}\n"))?;
    let text = mend(&home, asked, (&shown, text))?;
    let program = match checked(&home, &shown, &text, asked.kind) {
        Ok(program) => program,
        Err(refused) if asked.is_json => {
            print!("{}", refused.json());
            return Ok(ExitCode::FAILURE);
        }
        Err(refused) => return Err(refused.text()),
    };
    if asked.command == "check" {
        return Ok(ExitCode::SUCCESS);
    }
    let made = |out: &Path| build(&home, &program, out, asked.kind).map_err(|e| format!("{e}\n"));
    if asked.command == "build" {
        let suffix = if asked.kind == Kind::Module { "so" } else { "" };
        let out = asked.out.clone().unwrap_or_else(|| asked.file.with_extension(suffix));
        if out == asked.file {
            return Err(format!("the output would replace {shown}; name another with -o\n"));
        }
        made(&out)?;
        return Ok(ExitCode::SUCCESS);
    }
    let out = std::env::temp_dir().join(format!("typethon-{}", std::process::id()));
    made(&out)?;
    let ended = Command::new(&out).status().map_err(|e| format!("{e}\n"));
    let _ = std::fs::remove_file(&out);
    let code = ended?.code().and_then(|code| u8::try_from(code).ok()).unwrap_or(1);
    Ok(ExitCode::from(code))
}

fn main() -> ExitCode {
    let Some(asked) = asked() else {
        told(USAGE);
        return ExitCode::from(2);
    };
    done(&asked).unwrap_or_else(|text| {
        told(&text);
        ExitCode::FAILURE
    })
}
