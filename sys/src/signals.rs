use std::ffi::c_int;
use std::io::Error;

use crate::processes::{done, small};
use crate::state::State;

const FAILED: usize = usize::MAX;
const IGNORED: usize = 1;

unsafe extern "C" {
    fn signal(number: c_int, how: usize) -> usize;
    fn raise(number: c_int) -> c_int;
    fn kill(of: c_int, number: c_int) -> c_int;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_signal_set(_state: &mut State, number: i64, is_ignored: bool) -> i64 {
    match unsafe { signal(small(number), usize::from(is_ignored)) } {
        FAILED => -i64::from(Error::last_os_error().raw_os_error().unwrap_or(0)),
        before => i64::from(before == IGNORED),
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_signal_raise(_state: &mut State, number: i64) -> i64 {
    let own = small(i64::from(std::process::id()));
    done(unsafe { if cfg!(target_os = "macos") { kill(own, small(number)) } else { raise(small(number)) } })
}
