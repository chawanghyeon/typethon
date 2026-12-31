use std::fmt::{Error, Write};
use std::mem::MaybeUninit;

const ROOM: usize = 400;
type Room = [MaybeUninit<u8>; ROOM];

pub(crate) struct Small {
    held: Room,
    used: usize,
}

impl Small {
    pub(crate) fn new() -> Self {
        Self { held: [const { MaybeUninit::uninit() }; ROOM], used: 0 }
    }

    pub(crate) fn bytes(&self) -> &[u8] {
        unsafe { std::slice::from_raw_parts(self.held.as_ptr().cast(), self.used) }
    }

    pub(crate) fn text(&self) -> &str {
        std::str::from_utf8(self.bytes()).unwrap_or("")
    }

    pub(crate) fn add(&mut self, bytes: &[u8]) -> Result<(), Error> {
        let room = self.held.get_mut(self.used..self.used + bytes.len()).ok_or(Error)?;
        unsafe { room.as_mut_ptr().cast::<u8>().copy_from_nonoverlapping(bytes.as_ptr(), bytes.len()) };
        self.used += bytes.len();
        Ok(())
    }

    pub(crate) fn fill(&mut self, byte: u8, count: usize) -> Result<(), Error> {
        let end = self.used.checked_add(count).ok_or(Error)?;
        self.held.get_mut(self.used..end).ok_or(Error)?.fill(MaybeUninit::new(byte));
        self.used = end;
        Ok(())
    }
}

impl Write for Small {
    fn write_str(&mut self, text: &str) -> Result<(), Error> {
        self.add(text.as_bytes())
    }
}
