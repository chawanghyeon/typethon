use std::path::Path;
use std::process::Command;

use crate::Failure;
use crate::tools::run;
use crate::workspace::Problem;

const IMAGE: &str = "typethon-rust-linux";

fn is_up() -> bool {
    Command::new("docker").arg("info").output().is_ok_and(|told| told.status.success())
}

pub(crate) fn problems(root: &Path) -> Result<Vec<Problem>, Failure> {
    let starts = !is_up();
    if starts {
        run(root, "colima", &["start"])?;
    }
    let mount = format!("{}:/work:ro", root.display());
    let file = "xtask/linux.Dockerfile";
    let mut found = run(root, "docker", &["build", "--quiet", "--tag", IMAGE, "--file", file, "xtask"])?;
    if found.is_empty() {
        let volumes = ["--volume", &mount, "--volume", "typethon-rust-target:/work/target"];
        let kept = ["--volume", "typethon-rust-registry:/usr/local/cargo/registry"];
        let args = [&["run", "--rm"][..], &volumes, &kept, &[IMAGE]].concat();
        found = run(root, "docker", &args)?;
    }
    if starts {
        run(root, "colima", &["stop"])?;
    }
    Ok(found)
}
