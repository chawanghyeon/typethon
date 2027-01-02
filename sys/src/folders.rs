use std::ffi::{CString, c_char, c_int, c_long, c_uint};
use std::fs::{self, DirBuilder, Metadata, OpenOptions, Permissions};
use std::io::{Error, Result};
use std::os::unix::fs::{self as unix, DirBuilderExt, FileTypeExt, MetadataExt, PermissionsExt};
use std::path::Path;
use std::time::UNIX_EPOCH;

use crate::files::{lent, told};
use crate::state::{State, Str, Text};

const HERE: c_int = if cfg!(target_os = "macos") { -2 } else { -100 };
const WRONG_BYTES: c_int = if cfg!(target_os = "macos") { 92 } else { 84 };
const NOW: c_long = if cfg!(target_os = "macos") { -1 } else { (1 << 30) - 1 };

unsafe extern "C" {
    fn access(path: *const c_char, mode: c_int) -> c_int;
    fn utimensat(home: c_int, path: *const c_char, times: *const [c_long; 4], flags: c_int) -> c_int;
}

fn named(path: Text) -> CString {
    CString::new(path.bytes()).unwrap_or_default()
}

fn bits(mode: i64) -> u32 {
    u32::try_from(mode & 0o7777).unwrap_or(0)
}

fn owner(id: i64) -> Option<c_uint> {
    c_uint::try_from(id).ok()
}

pub(crate) fn text_of(path: &Path) -> Result<&str> {
    path.to_str().ok_or_else(|| Error::from_raw_os_error(WRONG_BYTES))
}

fn given(state: &mut State, found: Result<String>, wrong: *mut i64) -> Str {
    let code = told(
        found
            .as_ref()
            .map(|_| 0)
            .map_err(|error| Error::from_raw_os_error(error.raw_os_error().unwrap_or(5))),
    );
    unsafe { wrong.write(-code) };
    Str::new(state, &found.unwrap_or_default())
}

fn number(value: u64) -> i64 {
    i64::try_from(value).unwrap_or(i64::MAX)
}

fn kind_of(found: fs::FileType) -> char {
    let others = [found.is_block_device(), found.is_char_device(), found.is_fifo(), found.is_socket()];
    match () {
        () if found.is_dir() => 'd',
        () if found.is_symlink() => 'l',
        () if others.contains(&true) => 'o',
        () => 'f',
    }
}

fn listed(path: &str) -> Result<String> {
    let mut all = String::new();
    for entry in fs::read_dir(path)? {
        let entry = entry?;
        all.push(entry.file_type().map_or('?', kind_of));
        all.push_str(text_of(Path::new(&entry.file_name()))?);
        all.push('\0');
    }
    Ok(all)
}

fn put(known: &Metadata, into: *mut i64) {
    let born = known.created().ok().and_then(|at| at.duration_since(UNIX_EPOCH).ok()).unwrap_or_default();
    let owners = [i64::from(known.mode()), number(known.ino()), number(known.dev()), number(known.nlink())];
    let sizes = [i64::from(known.uid()), i64::from(known.gid()), number(known.size())];
    let read = [known.atime(), known.atime_nsec(), known.mtime(), known.mtime_nsec()];
    let changed = [known.ctime(), known.ctime_nsec(), number(born.as_secs()), i64::from(born.subsec_nanos())];
    let blocks = [number(known.blocks()), number(known.blksize()), number(known.rdev())];
    let all = owners.into_iter().chain(sizes).chain(read).chain(changed).chain(blocks);
    all.enumerate().for_each(|(at, part)| unsafe { into.add(at).write(part) });
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_stat(_state: &mut State, path: Text, follow: bool, into: *mut i64) -> i64 {
    let known = if follow { fs::metadata(path.read()) } else { fs::symlink_metadata(path.read()) };
    told(known.map(|known| put(&known, into)).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_file_stat(_state: &mut State, file: i64, into: *mut i64) -> i64 {
    told(lent(file).metadata().map(|known| put(&known, into)).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_folder_list(state: &mut State, path: Text, wrong: *mut i64) -> Str {
    given(state, listed(path.read()), wrong)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_folder_make(_state: &mut State, path: Text, mode: i64) -> i64 {
    told(DirBuilder::new().mode(bits(mode)).create(path.read()).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_folder_remove(_state: &mut State, path: Text) -> i64 {
    told(fs::remove_dir(path.read()).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_folder_enter(_state: &mut State, path: Text) -> i64 {
    told(std::env::set_current_dir(path.read()).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_folder_here(state: &mut State, wrong: *mut i64) -> Str {
    let found = std::env::current_dir().and_then(|path| text_of(&path).map(str::to_owned));
    given(state, found, wrong)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_remove(_state: &mut State, path: Text) -> i64 {
    told(fs::remove_file(path.read()).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_rename(_state: &mut State, from: Text, to: Text) -> i64 {
    told(fs::rename(from.read(), to.read()).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_link(_state: &mut State, from: Text, to: Text, is_symbolic: bool) -> i64 {
    let (from, to) = (from.read(), to.read());
    told(if is_symbolic { unix::symlink(from, to) } else { fs::hard_link(from, to) }.map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_target(state: &mut State, path: Text, wrong: *mut i64) -> Str {
    let found = fs::read_link(path.read()).and_then(|path| text_of(&path).map(str::to_owned));
    given(state, found, wrong)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_mode(_state: &mut State, path: Text, mode: i64) -> i64 {
    told(fs::set_permissions(path.read(), Permissions::from_mode(bits(mode))).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_owner(_state: &mut State, path: Text, user: i64, group: i64) -> i64 {
    told(unix::chown(path.read(), owner(user), owner(group)).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_cut(_state: &mut State, path: Text, long: i64) -> i64 {
    let long = u64::try_from(long).map_err(|_| Error::from_raw_os_error(22));
    let cut = |long| OpenOptions::new().write(true).open(path.read())?.set_len(long);
    told(long.and_then(cut).map(|()| 0))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_allows(_state: &mut State, path: Text, mode: i64) -> bool {
    unsafe { access(named(path).as_ptr(), c_int::try_from(mode).unwrap_or(c_int::MAX)) == 0 }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_path_times(_state: &mut State, path: Text, times: *const i64, is_now: bool) -> i64 {
    let given = if is_now { [0, NOW, 0, NOW] } else { unsafe { times.cast::<[c_long; 4]>().read() } };
    let done = unsafe { utimensat(HERE, named(path).as_ptr(), &raw const given, 0) };
    told(if done < 0 { Err(Error::last_os_error()) } else { Ok(0) })
}
