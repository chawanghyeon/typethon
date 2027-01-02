use std::io;
use std::path::{Path, PathBuf};
use std::process::Command;
use std::time::SystemTime;

use codegen::{Entry, chooser, emit};
use store::key;

use crate::gathered::{How, gathered};
use crate::joined::joined;
use crate::make::{Effort, compiler, edition, link, object, run, runtime_edition, unit, unless_made};
use crate::{Checked, Home, Kind};

const SHARED: [&str; 8] = [
    "-dynamiclib",
    "-Wl,-dead_strip",
    "-Wl,-dead_strip_dylibs",
    "-lz",
    "-Wl,-unexported_symbol,_tt_py*",
    "-Wl,-unexported_symbol,_tt_module*",
    "-undefined",
    "dynamic_lookup",
];

fn changed(path: &Path) -> io::Result<SystemTime> {
    std::fs::metadata(path)?.modified()
}

fn shared(home: &Home) -> io::Result<PathBuf> {
    let out = home.runtime.with_extension("dylib");
    if changed(&out).is_ok_and(|made| changed(&home.runtime).is_ok_and(|written| written < made)) {
        return Ok(out);
    }
    let whole = format!("-Wl,-force_load,{}", home.runtime.display());
    let named = format!("-Wl,-install_name,{}", out.display());
    run(Command::new(compiler()).args(SHARED).args([whole, named]).arg("-o").arg(&out))?;
    Ok(out)
}

fn runtime(home: &Home, effort: Effort) -> io::Result<(PathBuf, String)> {
    if effort == Effort::Quick && cfg!(target_os = "macos") {
        let made = home.shared.get_or_init(|| shared(home).map_err(|error| error.to_string()));
        return made.clone().map(|path| (path, String::new())).map_err(io::Error::other);
    }
    Ok((home.runtime.clone(), runtime_edition(home)?))
}

pub fn build_together(home: &Home, programs: &[&Checked], out: &Path, effort: Effort) -> io::Result<()> {
    let (runtime, about) = runtime(home, effort)?;
    let (clang, place) = (edition(&compiler()), runtime.display().to_string());
    let keys = programs.iter().map(|program| program.key.as_str());
    let of: Vec<&str> = [effort.option(), &clang, &place, &about].into_iter().chain(keys).collect();
    unless_made(home, &of, out, |store| {
        let mut names = Vec::new();
        let mut codes = Vec::new();
        for program in programs {
            let text = program.sources.0.first().map_or("", |source| source.text.as_str());
            let name = format!("main_{}", key(&[text]));
            codes.push(emit(&unit(home, program)?, &Entry::Named(&name)));
            names.push(name);
        }
        let mut objects = gathered((home, store), &joined(&codes), &How { effort, copied: 300, parts: 1 })?;
        objects.push(object(store, &chooser(&names), effort)?);
        link(&runtime, &objects, out, Kind::Program)
    })
}
