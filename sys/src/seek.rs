use std::ffi::{c_int, c_void};

const MISSES: usize = 64;

unsafe extern "C" {
    fn memchr(place: *const c_void, byte: c_int, size: usize) -> *const c_void;
}

fn seek_byte(text: &[u8], byte: u8) -> Option<usize> {
    let found = unsafe { memchr(text.as_ptr().cast(), c_int::from(byte), text.len()) };
    (!found.is_null()).then(|| found.addr() - text.as_ptr().addr())
}

pub(crate) fn sought(text: &[u8], part: &[u8]) -> Option<usize> {
    let Some((first, rest)) = part.split_first() else {
        return Some(0);
    };
    let last = text.len().checked_sub(rest.len())?;
    let mut at = 0;
    let mut missed = 0;
    while at < last {
        at += seek_byte(&text[at..last], *first)?;
        if text[at + 1..].starts_with(rest) {
            return Some(at);
        }
        at += 1;
        missed += 1;
        if missed > MISSES + at / 8 {
            while text.get(at).is_some_and(|byte| byte & 0xc0 == 0x80) {
                at += 1;
            }
            if let (Ok(text), Ok(part)) = (std::str::from_utf8(&text[at..]), std::str::from_utf8(part)) {
                return text.find(part).map(|more| at + more);
            }
            missed = 0;
        }
    }
    None
}

pub(crate) struct Parts<'t> {
    text: &'t [u8],
    part: &'t [u8],
    at: usize,
}

pub(crate) fn all<'t>(text: &'t str, part: &'t str) -> Parts<'t> {
    Parts { text: text.as_bytes(), part: part.as_bytes(), at: 0 }
}

impl Iterator for Parts<'_> {
    type Item = usize;

    fn next(&mut self) -> Option<usize> {
        let found = self.at + sought(self.text.get(self.at..)?, self.part)?;
        self.at = found + self.part.len();
        Some(found)
    }
}
