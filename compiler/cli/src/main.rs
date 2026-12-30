use std::io::Write;
use std::path::{Path, PathBuf};
use std::process::{Command, ExitCode};

use driver::{Home, Kind, build, checked};

const USAGE: &str = "usage: typethon check FILE [--module]
       typethon build FILE [--module] [-o OUT]
       typethon run FILE
";

struct Asked {
    command: String,
    file: PathBuf,
    out: Option<PathBuf>,
    kind: Kind,
}

fn asked() -> Option<Asked> {
    let mut words = std::env::args().skip(1);
    let command = words.next()?;
    let mut found = Asked { command, file: PathBuf::new(), out: None, kind: Kind::Program };
    while let Some(word) = words.next() {
        match word.as_str() {
            "--module" => found.kind = Kind::Module,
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

fn done(asked: &Asked) -> Result<ExitCode, String> {
    let shown = asked.file.display().to_string();
    let text = std::fs::read_to_string(&asked.file).map_err(|e| format!("cannot read {shown}: {e}\n"))?;
    let home = Home::find().map_err(|e| format!("{e}\n"))?;
    let program = checked(&home, &shown, &text, asked.kind)?;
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
