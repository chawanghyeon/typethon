use std::ffi::{c_int, c_long};
use std::hash::{BuildHasher, Hasher, RandomState};
use std::time::Duration;

use crate::output::flush;
use crate::state::State;

const MONOTONIC: c_int = if cfg!(target_os = "macos") { 6 } else { 1 };

unsafe extern "C" {
    fn clock_gettime(clock: c_int, into: *mut [c_long; 2]) -> c_int;
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_monotonic(_state: &mut State) -> f64 {
    let mut now = [0; 2];
    unsafe { clock_gettime(MONOTONIC, &raw mut now) };
    let [seconds, rest] = now.map(|part| u64::try_from(part).unwrap_or(0));
    (Duration::from_secs(seconds) + Duration::from_nanos(rest)).as_secs_f64()
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_pause(state: &mut State, seconds: f64) -> bool {
    flush(state);
    std::thread::sleep(Duration::try_from_secs_f64(seconds).unwrap_or(Duration::ZERO));
    false
}

#[unsafe(no_mangle)]
extern "C" fn tt_entropy(_state: &mut State) -> i64 {
    RandomState::new().build_hasher().finish().cast_signed()
}
