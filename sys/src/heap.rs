use std::ffi::{c_int, c_void};
use std::ptr::null_mut;

use crate::cursor::Cursor;

const STEP: usize = 16;
const KINDS: usize = 64;
const PAGE: usize = 1 << 16;
const REGION: usize = 1 << 36;
const HEAD: usize = STEP;

unsafe extern "C" {
    fn malloc(size: usize) -> *mut c_void;
    fn realloc(place: *mut c_void, size: usize) -> *mut c_void;
    fn free(place: *mut c_void);
    fn mmap(at: *mut c_void, size: usize, may: c_int, how: c_int, file: c_int, from: i64) -> *mut c_void;
    #[cfg_attr(target_os = "macos", link_name = "malloc_size")]
    fn malloc_usable_size(place: *mut c_void) -> usize;
}

#[repr(C)]
pub(crate) struct Heap {
    region: usize,
    limit: usize,
    free: [*mut c_void; KINDS],
    next: [*mut c_void; KINDS],
    left: [usize; KINDS],
    used: usize,
    grown: *mut c_void,
    room: usize,
    pub(crate) cursor: Cursor,
}

fn reserved() -> usize {
    const READ_AND_WRITE: c_int = 3;
    const OWN: c_int = if cfg!(target_os = "macos") { 0x1042 } else { 0x4022 };
    if std::env::var_os("TYPETHON_MALLOC").is_some() {
        return 0;
    }
    let made = unsafe { mmap(null_mut(), REGION + PAGE, READ_AND_WRITE, OWN, -1, 0) };
    if made.addr() == usize::MAX { 0 } else { made.expose_provenance().next_multiple_of(PAGE) }
}

impl Heap {
    #[inline]
    fn holds(&self, place: *mut c_void) -> bool {
        place.addr().wrapping_sub(self.region) < self.limit
    }

    #[inline]
    pub(crate) fn take(&mut self, size: usize) -> *mut c_void {
        let kind = size.max(1).div_ceil(STEP) - 1;
        if kind >= KINDS {
            return unsafe { malloc(size) };
        }
        let first = self.free[kind];
        if first.is_null() {
            return self.fresh(kind);
        }
        self.free[kind] = unsafe { *first.cast::<*mut c_void>() };
        first
    }

    fn fresh(&mut self, kind: usize) -> *mut c_void {
        let size = (kind + 1) * STEP;
        if self.left[kind] == 0 {
            if self.region == 0 {
                self.region = reserved().max(1);
                self.limit = if self.region == 1 { 0 } else { REGION };
            }
            if self.used + PAGE > self.limit {
                return unsafe { malloc(size) };
            }
            let page = std::ptr::with_exposed_provenance_mut::<usize>(self.region + self.used);
            self.used += PAGE;
            unsafe { *page = kind };
            self.next[kind] = page.wrapping_byte_add(HEAD).cast();
            self.left[kind] = (PAGE - HEAD) / size;
        }
        let made = self.next[kind];
        self.next[kind] = made.wrapping_byte_add(size);
        self.left[kind] -= 1;
        made
    }

    fn forget_cursor(&mut self, place: *mut c_void) {
        if self.cursor.start == place.wrapping_byte_add(crate::state::HEADER).cast() {
            self.cursor.start = std::ptr::null();
        }
    }

    #[inline]
    fn kind_of(place: *mut c_void) -> usize {
        unsafe { *place.map_addr(|at| at & !(PAGE - 1)).cast::<usize>() }
    }

    #[inline]
    pub(crate) fn give(&mut self, place: *mut c_void) {
        if !self.holds(place) {
            if place == self.grown {
                self.grown = null_mut();
            }
            self.forget_cursor(place);
            return unsafe { free(place) };
        }
        let kind = Self::kind_of(place);
        unsafe { *place.cast::<*mut c_void>() = self.free[kind] };
        self.free[kind] = place;
    }

    #[inline]
    pub(crate) fn room(&mut self, place: *mut c_void) -> usize {
        if place == self.grown {
            return self.room;
        }
        if self.holds(place) {
            return (Self::kind_of(place) + 1) * STEP;
        }
        self.grown = place;
        self.room = unsafe { malloc_usable_size(place) };
        self.room
    }

    pub(crate) fn grown(&mut self, place: *mut c_void, size: usize) -> *mut c_void {
        if !self.holds(place) {
            self.grown = null_mut();
            self.forget_cursor(place);
            return unsafe { realloc(place, size) };
        }
        let room = self.room(place);
        let made = self.take(size);
        if !made.is_null() {
            unsafe { made.copy_from_nonoverlapping(place, room.min(size)) };
            self.give(place);
        }
        made
    }
}
