mod blake;
#[cfg(target_arch = "aarch64")]
mod hard;
mod keccak;
mod md5;
mod sha;
mod tables;

use crate::state::{State, Str, Text};

const MD5: i64 = 0;
const SHA1: i64 = 1;
const SHA256: i64 = 2;
const SHA512: i64 = 3;
const KECCAK: i64 = 4;
const SHAKE: i64 = 5;
const BLAKE2B: i64 = 6;
const BLAKE2S: i64 = 7;
const WIDEST: usize = 168;

#[derive(Clone)]
#[repr(C)]
struct Digest {
    kind: i64,
    rate: usize,
    total: u64,
    filled: usize,
    words: [u64; 25],
    block: [u8; WIDEST],
}

fn lanes<const SIZE: usize>(block: &[u8]) -> impl Iterator<Item = [u8; SIZE]> + '_ {
    block.chunks_exact(SIZE).map(|lane| {
        let mut held = [0; SIZE];
        held.copy_from_slice(lane);
        held
    })
}

#[cfg(target_arch = "aarch64")]
fn mix_256(words: &mut [u64; 25], block: &[u8]) {
    if !hard::mix_256(words, block) {
        sha::mix_256(words, block);
    }
}

#[cfg(not(target_arch = "aarch64"))]
fn mix_256(words: &mut [u64; 25], block: &[u8]) {
    sha::mix_256(words, block);
}

impl Digest {
    fn mix(&mut self, block: &[u8], is_last: bool) {
        match self.kind {
            MD5 => md5::mix(&mut self.words, block),
            SHA1 => sha::mix_1(&mut self.words, block),
            SHA256 => mix_256(&mut self.words, block),
            SHA512 => sha::mix_512(&mut self.words, block),
            BLAKE2B => blake::mix_b(&mut self.words, block, self.total, is_last),
            BLAKE2S => blake::mix_s(&mut self.words, block, self.total, is_last),
            _ => keccak::mix(&mut self.words, block),
        }
    }

    fn is_blake(&self) -> bool {
        self.kind >= BLAKE2B
    }

    fn mix_kept(&mut self, is_last: bool) {
        let block = self.block;
        self.mix(&block[..self.rate], is_last);
        self.filled = 0;
    }

    fn feed(&mut self, mut data: &[u8]) {
        let kept = usize::from(self.is_blake());
        while !data.is_empty() {
            if self.filled == self.rate {
                self.mix_kept(false);
            }
            if self.filled == 0 && data.len() >= self.rate + kept {
                let (block, rest) = data.split_at(self.rate);
                self.total = self.total.wrapping_add(self.rate as u64);
                self.mix(block, false);
                data = rest;
                continue;
            }
            let (part, rest) = data.split_at(data.len().min(self.rate - self.filled));
            self.block[self.filled..self.filled + part.len()].copy_from_slice(part);
            self.filled += part.len();
            self.total = self.total.wrapping_add(part.len() as u64);
            data = rest;
            if self.filled == self.rate && !self.is_blake() {
                self.mix_kept(false);
            }
        }
    }

    fn close_long(&mut self) {
        let bits = self.total.wrapping_mul(8);
        let wide = if self.kind == SHA512 { 16 } else { 8 };
        self.block[self.filled] = 0x80;
        self.block[self.filled + 1..].fill(0);
        if self.filled + 1 + wide > self.rate {
            self.mix_kept(false);
            self.block.fill(0);
        }
        let bits = if self.kind == MD5 { bits.to_le_bytes() } else { bits.to_be_bytes() };
        self.block[self.rate - 8..self.rate].copy_from_slice(&bits);
        self.mix_kept(true);
    }

    fn close(&mut self) {
        match self.kind {
            KECCAK | SHAKE => {
                self.block[self.filled..].fill(0);
                self.block[self.filled] = if self.kind == KECCAK { 0x06 } else { 0x1f };
                self.block[self.rate - 1] |= 0x80;
                self.mix_kept(true);
            }
            BLAKE2B | BLAKE2S => {
                self.block[self.filled..].fill(0);
                self.mix_kept(true);
            }
            _ => self.close_long(),
        }
    }

    fn shown(&self) -> Vec<u8> {
        let words = self.words.iter();
        match self.kind {
            MD5 | BLAKE2S => words.flat_map(|word| sha::low(*word).to_le_bytes()).collect(),
            SHA1 | SHA256 => words.flat_map(|word| sha::low(*word).to_be_bytes()).collect(),
            SHA512 => words.flat_map(|word| word.to_be_bytes()).collect(),
            _ => words.flat_map(|word| word.to_le_bytes()).collect(),
        }
    }

    fn ended(&self, size: usize) -> Vec<u8> {
        let mut last = self.clone();
        last.close();
        let mut out = Vec::with_capacity(size);
        while out.len() < size {
            if !out.is_empty() {
                keccak::stir(&mut last.words);
            }
            let wide = if matches!(last.kind, KECCAK | SHAKE) { last.rate } else { size };
            out.extend(last.shown().into_iter().take(wide.min(size - out.len())));
        }
        out
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_digest_start(
    _state: &mut State,
    into: Text,
    kind: i64,
    rate: i64,
    seed: Text,
) -> bool {
    let mut words = [0; 25];
    let wide = usize::try_from(rate).unwrap_or(WIDEST);
    match kind {
        MD5 | SHA1 => sha::start_1(&mut words),
        SHA256 | SHA512 => sha::start(&mut words, kind == SHA256, seed.bytes().is_empty()),
        BLAKE2B | BLAKE2S => blake::start(&mut words, kind == BLAKE2S, seed.bytes()),
        _ => {}
    }
    let made = Digest { kind, rate: wide, total: 0, filled: 0, words, block: [0; WIDEST] };
    unsafe { into.start.cast_mut().cast::<Digest>().write(made) };
    true
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_digest_feed(_state: &mut State, into: Text, data: Text) -> bool {
    let into = unsafe { &mut *into.start.cast_mut().cast::<Digest>() };
    into.feed(data.bytes());
    true
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_digest_end(state: &mut State, of: Text, size: i64) -> Str {
    let of = unsafe { &*of.start.cast::<Digest>() };
    Str::held(state, &of.ended(usize::try_from(size).unwrap_or(0)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_digest_rounds(
    state: &mut State,
    keyed: Text,
    first: Text,
    size: i64,
    rounds: i64,
) -> Str {
    let keyed = unsafe { &*keyed.start.cast::<[Digest; 2]>() };
    let size = usize::try_from(size).unwrap_or(0);
    let signed = |data: &[u8]| {
        let [mut inner, mut outer] = keyed.clone();
        inner.feed(data);
        outer.feed(&inner.ended(size));
        outer.ended(size)
    };
    let mut last = signed(first.bytes());
    let mut all = last.clone();
    for _ in 1..rounds {
        last = signed(&last);
        all.iter_mut().zip(&last).for_each(|(one, more)| *one ^= more);
    }
    Str::held(state, &all)
}
