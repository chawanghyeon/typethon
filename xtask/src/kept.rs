use std::fs;
use std::path::PathBuf;

use xxhash_rust::xxh3::Xxh3;

use crate::Failure;
use crate::workspace::Problem;

pub(crate) struct Kept {
    pub(crate) folder: PathBuf,
}

impl Kept {
    pub(crate) fn unless_passed(
        &self,
        name: &str,
        read: &[PathBuf],
        check: impl FnOnce() -> Result<Vec<Problem>, Failure>,
    ) -> Result<Vec<Problem>, Failure> {
        let mut hash = Xxh3::new();
        for path in read {
            hash.update(path.as_os_str().as_encoded_bytes());
            hash.update(&fs::read(path)?);
        }
        let mark = self.folder.join(format!("{name}-{:032x}", hash.digest128()));
        if mark.exists() {
            return Ok(Vec::new());
        }
        let found = check()?;
        if found.is_empty() {
            fs::create_dir_all(&self.folder)?;
            fs::write(mark, "")?;
        }
        Ok(found)
    }
}
