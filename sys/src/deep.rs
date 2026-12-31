use std::ffi::c_void;

use crate::state::{State, tt_alloc, tt_free};

const DEEPEST: usize = 200;
const HEAD: usize = 32;

type Drops = unsafe extern "C" fn(*mut c_void);

#[repr(C, align(16))]
struct Kept {
    next: *mut Self,
    drops: Drops,
}

const _: () = assert!(size_of::<Kept>() <= HEAD);

#[repr(C)]
pub(crate) struct Waiting {
    depth: usize,
    first: *mut Kept,
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_drop(state: *mut State, drops: Drops, from: *mut c_void, size: usize) {
    unsafe {
        if (*state).waiting.depth >= DEEPEST {
            let kept = tt_alloc(&mut *state, HEAD + size).cast::<Kept>();
            kept.write(Kept { next: (*state).waiting.first, drops });
            std::ptr::copy_nonoverlapping(from.cast::<u8>(), kept.cast::<u8>().add(HEAD), size);
            (*state).waiting.first = kept;
            return;
        }
        (*state).waiting.depth += 1;
        drops(from);
        tt_drop_kept(state);
        (*state).waiting.depth -= 1;
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_drop_kept(state: *mut State) {
    unsafe {
        while (*state).waiting.depth == 1 && !(*state).waiting.first.is_null() {
            let kept = (*state).waiting.first;
            (*state).waiting.first = (*kept).next;
            ((*kept).drops)(kept.cast::<u8>().add(HEAD).cast());
            tt_free(&mut *state, kept.cast());
        }
    }
}
