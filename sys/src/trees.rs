use std::fs::{self, File, OpenOptions, Permissions};
use std::io::{Error, ErrorKind, Result};
use std::os::unix::fs::{OpenOptionsExt, PermissionsExt};
use std::path::{Path, PathBuf};

use crate::files::told;
use crate::folders::text_of;
use crate::state::{State, Str, Text};

const AT_ONCE: i32 = if cfg!(target_os = "macos") { 4 } else { 0o4000 };
const NO_FOLDER: i32 = 20;
const IS_LINK: i64 = 1 << 32;

struct Removal {
    ignores: bool,
    forces: bool,
    failed: Option<(PathBuf, Error)>,
}

#[cfg(target_os = "macos")]
fn unlocked(path: &Path) {
    use std::ffi::{CString, c_char, c_int};
    use std::os::unix::ffi::OsStrExt;
    unsafe extern "C" {
        fn lchflags(path: *const c_char, flags: u32) -> c_int;
    }
    if let Ok(path) = CString::new(path.as_os_str().as_bytes()) {
        unsafe { lchflags(path.as_ptr(), 0) };
    }
}

#[cfg(not(target_os = "macos"))]
fn unlocked(_: &Path) {}

fn opened_up(path: &Path) {
    path.parent().into_iter().chain([path]).for_each(unlocked);
    let is_folder = fs::symlink_metadata(path).is_ok_and(|known| known.is_dir());
    for folder in path.parent().into_iter().chain(is_folder.then_some(path)) {
        let _ = fs::set_permissions(folder, Permissions::from_mode(0o700));
    }
}

fn opened(path: &Path) -> Result<File> {
    OpenOptions::new().read(true).custom_flags(AT_ONCE).open(path)
}

fn entries(path: &Path) -> Result<Vec<fs::DirEntry>> {
    fs::read_dir(path)?.collect()
}

impl Removal {
    fn tried<T>(&mut self, path: &Path, act: impl Fn(&Path) -> Result<T>) -> Option<T> {
        let mut done = act(path);
        if self.forces && matches!(&done, Err(error) if error.kind() == ErrorKind::PermissionDenied) {
            opened_up(path);
            done = act(path);
        }
        match done {
            Ok(made) => return Some(made),
            Err(error) if error.kind() != ErrorKind::NotFound && !self.ignores => {
                self.failed = Some((path.to_owned(), error));
            }
            Err(_) => {}
        }
        None
    }

    fn folder(&mut self, path: &Path) {
        if fs::remove_dir_all(path).is_ok() {
            return;
        }
        for entry in self.tried(path, entries).unwrap_or_default() {
            if entry.file_type().is_ok_and(|kind| kind.is_dir()) {
                self.folder(&entry.path());
            } else {
                self.tried(&entry.path(), |path| fs::remove_file(path));
                self.failed = self.failed.take().map(|(_, error)| (path.to_owned(), error));
            }
            if self.failed.is_some() {
                return;
            }
        }
        if self.failed.is_none() {
            self.tried(path, |path| fs::remove_dir(path));
        }
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_tree_remove(
    state: &mut State,
    path: Text,
    ignores: bool,
    forces: bool,
    wrong: *mut i64,
) -> Str {
    let path = Path::new(path.read());
    let mut removal = Removal { ignores, forces, failed: None };
    let known = fs::symlink_metadata(path)
        .and_then(|known| if forces { Ok(known) } else { opened(path).map(|_| known) });
    let code = match known {
        Err(error) => -told(Err(error)),
        Ok(known) if known.is_symlink() => IS_LINK,
        Ok(known) if !known.is_dir() => i64::from(NO_FOLDER),
        Ok(_) => {
            removal.folder(path);
            0
        }
    };
    let (place, code) = match removal.failed {
        Some((place, error)) => (place, -told(Err(error))),
        None => (path.to_owned(), code),
    };
    unsafe { wrong.write(if ignores { 0 } else { code }) };
    Str::new(state, text_of(&place).unwrap_or_default())
}
