use std::ffi::{CStr, c_char, c_int, c_void};

pub(crate) type Pointer = *mut c_void;

unsafe extern "C" {
    fn dlopen(path: *const c_char, how: c_int) -> Pointer;
    fn dlsym(library: Pointer, name: *const c_char) -> Pointer;
    fn dlclose(library: Pointer) -> c_int;
}

const NOW: c_int = 2;

pub(crate) unsafe fn named<F: Copy>(library: Pointer, name: &CStr) -> Option<F> {
    unsafe {
        let found = dlsym(library, name.as_ptr());
        if found.is_null() { None } else { Some(std::mem::transmute_copy(&found)) }
    }
}

pub(crate) fn first<C>(paths: &[&CStr], calls: unsafe fn(Pointer) -> Option<C>) -> Option<C> {
    paths.iter().find_map(|path| unsafe {
        let library = dlopen(path.as_ptr(), NOW);
        if library.is_null() {
            return None;
        }
        let found = calls(library);
        if found.is_none() {
            dlclose(library);
        }
        found
    })
}
