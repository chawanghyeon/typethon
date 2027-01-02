use crate::cursor::byte_of;
use crate::letters;
use crate::state::{State, Text};
use crate::strings::{is_space, signed, size};

const GROUPS: [&str; 35] = [
    "Ii\u{130}\u{131}",
    "Kk\u{212a}",
    "Ss\u{17f}",
    "\u{b5}\u{39c}\u{3bc}",
    "\u{c5}\u{e5}\u{212b}",
    "\u{df}\u{1e9e}",
    "\u{1c4}\u{1c5}\u{1c6}",
    "\u{1c7}\u{1c8}\u{1c9}",
    "\u{1ca}\u{1cb}\u{1cc}",
    "\u{1f1}\u{1f2}\u{1f3}",
    "\u{345}\u{399}\u{3b9}\u{1fbe}",
    "\u{390}\u{1fd3}",
    "\u{392}\u{3b2}\u{3d0}",
    "\u{395}\u{3b5}\u{3f5}",
    "\u{398}\u{3b8}\u{3d1}\u{3f4}",
    "\u{39a}\u{3ba}\u{3f0}",
    "\u{3a0}\u{3c0}\u{3d6}",
    "\u{3a1}\u{3c1}\u{3f1}",
    "\u{3a3}\u{3c2}\u{3c3}",
    "\u{3a6}\u{3c6}\u{3d5}",
    "\u{3a9}\u{3c9}\u{2126}",
    "\u{3b0}\u{1fe3}",
    "\u{412}\u{432}\u{1c80}",
    "\u{414}\u{434}\u{1c81}",
    "\u{41e}\u{43e}\u{1c82}",
    "\u{421}\u{441}\u{1c83}",
    "\u{422}\u{442}\u{1c84}\u{1c85}",
    "\u{42a}\u{44a}\u{1c86}",
    "\u{462}\u{463}\u{1c87}",
    "\u{1c88}\u{a64a}\u{a64b}",
    "\u{1e60}\u{1e61}\u{1e9b}",
    "\u{1fb3}\u{1fbc}",
    "\u{1fc3}\u{1fcc}",
    "\u{1ff3}\u{1ffc}",
    "\u{fb05}\u{fb06}",
];

fn letter_of(number: i64) -> Option<char> {
    u32::try_from(number).ok().and_then(char::from_u32)
}

fn single(mut letters: impl Iterator<Item = char>) -> Option<char> {
    letters.next().filter(|_| letters.next().is_none())
}

fn partner(letter: char) -> Option<char> {
    if ('\u{1f80}'..='\u{1faf}').contains(&letter) {
        return char::from_u32(u32::from(letter) ^ 8);
    }
    let lower = single(letter.to_lowercase()).filter(|other| *other != letter);
    lower.or_else(|| single(letter.to_uppercase()).filter(|other| *other != letter))
}

fn other(letter: char, at: usize) -> Option<char> {
    if let Some(group) = GROUPS.iter().find(|group| group.contains(letter)) {
        return group.chars().filter(|one| *one != letter).nth(at);
    }
    partner(letter).filter(|_| at == 0)
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letter_other(_state: &mut State, letter: i64, at: i64) -> i64 {
    letter_of(letter)
        .and_then(|letter| other(letter, size(at)))
        .map_or(-1, |found| i64::from(u32::from(found)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letter_lower(_state: &mut State, letter: i64) -> i64 {
    let lower = letter_of(letter).and_then(|letter| letter.to_lowercase().next());
    lower.map_or(letter, |found| i64::from(u32::from(found)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letter_is(_state: &mut State, letter: i64, how: i64) -> bool {
    letter_of(letter).is_some_and(|letter| match how {
        0 => letters::decimal(letter).is_some(),
        1 => is_space(letter),
        _ => letters::is_word(letter),
    })
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letter_byte(state: &mut State, text: Text, letter: i64) -> i64 {
    signed(byte_of(state, text, size(letter)))
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_letters_in(_state: &mut State, text: Text, start: i64, stop: i64) -> i64 {
    let part = &text.bytes()[size(start)..size(stop)];
    if text.is_ascii() {
        return signed(part.len());
    }
    signed(part.iter().filter(|byte| **byte & 192 != 128).count())
}
