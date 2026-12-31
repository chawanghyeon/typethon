static FOLDED_MOVED: [(u32, u32, i32); 24] = [
    (0xb5, 0xb5, 775),
    (0x17f, 0x17f, -268),
    (0x345, 0x345, 116),
    (0x3c2, 0x3c2, 1),
    (0x3d0, 0x3d0, -30),
    (0x3d1, 0x3d1, -25),
    (0x3d5, 0x3d5, -15),
    (0x3d6, 0x3d6, -22),
    (0x3f0, 0x3f0, -54),
    (0x3f1, 0x3f1, -48),
    (0x3f5, 0x3f5, -64),
    (0x13a0, 0x13f5, 0),
    (0x13f8, 0x13fd, -8),
    (0x1c80, 0x1c80, -6222),
    (0x1c81, 0x1c81, -6221),
    (0x1c82, 0x1c82, -6212),
    (0x1c83, 0x1c84, -6210),
    (0x1c85, 0x1c85, -6211),
    (0x1c86, 0x1c86, -6204),
    (0x1c87, 0x1c87, -6180),
    (0x1c88, 0x1c88, 35267),
    (0x1e9b, 0x1e9b, -58),
    (0x1fbe, 0x1fbe, -7173),
    (0xab70, 0xabbf, -38864),
];

static FOLDED_SPREAD: [(char, &str); 103] = [
    ('\u{df}', "\u{73}\u{73}"),
    ('\u{149}', "\u{2bc}\u{6e}"),
    ('\u{1f0}', "\u{6a}\u{30c}"),
    ('\u{390}', "\u{3b9}\u{308}\u{301}"),
    ('\u{3b0}', "\u{3c5}\u{308}\u{301}"),
    ('\u{587}', "\u{565}\u{582}"),
    ('\u{1e96}', "\u{68}\u{331}"),
    ('\u{1e97}', "\u{74}\u{308}"),
    ('\u{1e98}', "\u{77}\u{30a}"),
    ('\u{1e99}', "\u{79}\u{30a}"),
    ('\u{1e9a}', "\u{61}\u{2be}"),
    ('\u{1e9e}', "\u{73}\u{73}"),
    ('\u{1f50}', "\u{3c5}\u{313}"),
    ('\u{1f52}', "\u{3c5}\u{313}\u{300}"),
    ('\u{1f54}', "\u{3c5}\u{313}\u{301}"),
    ('\u{1f56}', "\u{3c5}\u{313}\u{342}"),
    ('\u{1f80}', "\u{1f00}\u{3b9}"),
    ('\u{1f81}', "\u{1f01}\u{3b9}"),
    ('\u{1f82}', "\u{1f02}\u{3b9}"),
    ('\u{1f83}', "\u{1f03}\u{3b9}"),
    ('\u{1f84}', "\u{1f04}\u{3b9}"),
    ('\u{1f85}', "\u{1f05}\u{3b9}"),
    ('\u{1f86}', "\u{1f06}\u{3b9}"),
    ('\u{1f87}', "\u{1f07}\u{3b9}"),
    ('\u{1f88}', "\u{1f00}\u{3b9}"),
    ('\u{1f89}', "\u{1f01}\u{3b9}"),
    ('\u{1f8a}', "\u{1f02}\u{3b9}"),
    ('\u{1f8b}', "\u{1f03}\u{3b9}"),
    ('\u{1f8c}', "\u{1f04}\u{3b9}"),
    ('\u{1f8d}', "\u{1f05}\u{3b9}"),
    ('\u{1f8e}', "\u{1f06}\u{3b9}"),
    ('\u{1f8f}', "\u{1f07}\u{3b9}"),
    ('\u{1f90}', "\u{1f20}\u{3b9}"),
    ('\u{1f91}', "\u{1f21}\u{3b9}"),
    ('\u{1f92}', "\u{1f22}\u{3b9}"),
    ('\u{1f93}', "\u{1f23}\u{3b9}"),
    ('\u{1f94}', "\u{1f24}\u{3b9}"),
    ('\u{1f95}', "\u{1f25}\u{3b9}"),
    ('\u{1f96}', "\u{1f26}\u{3b9}"),
    ('\u{1f97}', "\u{1f27}\u{3b9}"),
    ('\u{1f98}', "\u{1f20}\u{3b9}"),
    ('\u{1f99}', "\u{1f21}\u{3b9}"),
    ('\u{1f9a}', "\u{1f22}\u{3b9}"),
    ('\u{1f9b}', "\u{1f23}\u{3b9}"),
    ('\u{1f9c}', "\u{1f24}\u{3b9}"),
    ('\u{1f9d}', "\u{1f25}\u{3b9}"),
    ('\u{1f9e}', "\u{1f26}\u{3b9}"),
    ('\u{1f9f}', "\u{1f27}\u{3b9}"),
    ('\u{1fa0}', "\u{1f60}\u{3b9}"),
    ('\u{1fa1}', "\u{1f61}\u{3b9}"),
    ('\u{1fa2}', "\u{1f62}\u{3b9}"),
    ('\u{1fa3}', "\u{1f63}\u{3b9}"),
    ('\u{1fa4}', "\u{1f64}\u{3b9}"),
    ('\u{1fa5}', "\u{1f65}\u{3b9}"),
    ('\u{1fa6}', "\u{1f66}\u{3b9}"),
    ('\u{1fa7}', "\u{1f67}\u{3b9}"),
    ('\u{1fa8}', "\u{1f60}\u{3b9}"),
    ('\u{1fa9}', "\u{1f61}\u{3b9}"),
    ('\u{1faa}', "\u{1f62}\u{3b9}"),
    ('\u{1fab}', "\u{1f63}\u{3b9}"),
    ('\u{1fac}', "\u{1f64}\u{3b9}"),
    ('\u{1fad}', "\u{1f65}\u{3b9}"),
    ('\u{1fae}', "\u{1f66}\u{3b9}"),
    ('\u{1faf}', "\u{1f67}\u{3b9}"),
    ('\u{1fb2}', "\u{1f70}\u{3b9}"),
    ('\u{1fb3}', "\u{3b1}\u{3b9}"),
    ('\u{1fb4}', "\u{3ac}\u{3b9}"),
    ('\u{1fb6}', "\u{3b1}\u{342}"),
    ('\u{1fb7}', "\u{3b1}\u{342}\u{3b9}"),
    ('\u{1fbc}', "\u{3b1}\u{3b9}"),
    ('\u{1fc2}', "\u{1f74}\u{3b9}"),
    ('\u{1fc3}', "\u{3b7}\u{3b9}"),
    ('\u{1fc4}', "\u{3ae}\u{3b9}"),
    ('\u{1fc6}', "\u{3b7}\u{342}"),
    ('\u{1fc7}', "\u{3b7}\u{342}\u{3b9}"),
    ('\u{1fcc}', "\u{3b7}\u{3b9}"),
    ('\u{1fd2}', "\u{3b9}\u{308}\u{300}"),
    ('\u{1fd3}', "\u{3b9}\u{308}\u{301}"),
    ('\u{1fd6}', "\u{3b9}\u{342}"),
    ('\u{1fd7}', "\u{3b9}\u{308}\u{342}"),
    ('\u{1fe2}', "\u{3c5}\u{308}\u{300}"),
    ('\u{1fe3}', "\u{3c5}\u{308}\u{301}"),
    ('\u{1fe4}', "\u{3c1}\u{313}"),
    ('\u{1fe6}', "\u{3c5}\u{342}"),
    ('\u{1fe7}', "\u{3c5}\u{308}\u{342}"),
    ('\u{1ff2}', "\u{1f7c}\u{3b9}"),
    ('\u{1ff3}', "\u{3c9}\u{3b9}"),
    ('\u{1ff4}', "\u{3ce}\u{3b9}"),
    ('\u{1ff6}', "\u{3c9}\u{342}"),
    ('\u{1ff7}', "\u{3c9}\u{342}\u{3b9}"),
    ('\u{1ffc}', "\u{3c9}\u{3b9}"),
    ('\u{fb00}', "\u{66}\u{66}"),
    ('\u{fb01}', "\u{66}\u{69}"),
    ('\u{fb02}', "\u{66}\u{6c}"),
    ('\u{fb03}', "\u{66}\u{66}\u{69}"),
    ('\u{fb04}', "\u{66}\u{66}\u{6c}"),
    ('\u{fb05}', "\u{73}\u{74}"),
    ('\u{fb06}', "\u{73}\u{74}"),
    ('\u{fb13}', "\u{574}\u{576}"),
    ('\u{fb14}', "\u{574}\u{565}"),
    ('\u{fb15}', "\u{574}\u{56b}"),
    ('\u{fb16}', "\u{57e}\u{576}"),
    ('\u{fb17}', "\u{574}\u{56d}"),
];

static TITLED_MOVED: [(u32, u32, i32); 26] = [
    (0x1c4, 0x1c4, 1),
    (0x1c5, 0x1c5, 0),
    (0x1c6, 0x1c6, -1),
    (0x1c7, 0x1c7, 1),
    (0x1c8, 0x1c8, 0),
    (0x1c9, 0x1c9, -1),
    (0x1ca, 0x1ca, 1),
    (0x1cb, 0x1cb, 0),
    (0x1cc, 0x1cc, -1),
    (0x1f1, 0x1f1, 1),
    (0x1f2, 0x1f2, 0),
    (0x1f3, 0x1f3, -1),
    (0x10d0, 0x10fa, 0),
    (0x10fd, 0x10ff, 0),
    (0x1f80, 0x1f87, 8),
    (0x1f88, 0x1f8f, 0),
    (0x1f90, 0x1f97, 8),
    (0x1f98, 0x1f9f, 0),
    (0x1fa0, 0x1fa7, 8),
    (0x1fa8, 0x1faf, 0),
    (0x1fb3, 0x1fb3, 9),
    (0x1fbc, 0x1fbc, 0),
    (0x1fc3, 0x1fc3, 9),
    (0x1fcc, 0x1fcc, 0),
    (0x1ff3, 0x1ff3, 9),
    (0x1ffc, 0x1ffc, 0),
];

static TITLED_SPREAD: [(char, &str); 23] = [
    ('\u{df}', "\u{53}\u{73}"),
    ('\u{587}', "\u{535}\u{582}"),
    ('\u{1fb2}', "\u{1fba}\u{345}"),
    ('\u{1fb4}', "\u{386}\u{345}"),
    ('\u{1fb7}', "\u{391}\u{342}\u{345}"),
    ('\u{1fc2}', "\u{1fca}\u{345}"),
    ('\u{1fc4}', "\u{389}\u{345}"),
    ('\u{1fc7}', "\u{397}\u{342}\u{345}"),
    ('\u{1ff2}', "\u{1ffa}\u{345}"),
    ('\u{1ff4}', "\u{38f}\u{345}"),
    ('\u{1ff7}', "\u{3a9}\u{342}\u{345}"),
    ('\u{fb00}', "\u{46}\u{66}"),
    ('\u{fb01}', "\u{46}\u{69}"),
    ('\u{fb02}', "\u{46}\u{6c}"),
    ('\u{fb03}', "\u{46}\u{66}\u{69}"),
    ('\u{fb04}', "\u{46}\u{66}\u{6c}"),
    ('\u{fb05}', "\u{53}\u{74}"),
    ('\u{fb06}', "\u{53}\u{74}"),
    ('\u{fb13}', "\u{544}\u{576}"),
    ('\u{fb14}', "\u{544}\u{565}"),
    ('\u{fb15}', "\u{544}\u{56b}"),
    ('\u{fb16}', "\u{54e}\u{576}"),
    ('\u{fb17}', "\u{544}\u{56d}"),
];

fn found(letter: char, moved: &[(u32, u32, i32)], spread: &'static [(char, &str)]) -> Option<String> {
    let code = u32::from(letter);
    let at = moved.partition_point(|row| row.1 < code);
    if let Some((_, _, by)) = moved.get(at).filter(|row| row.0 <= code) {
        return code.checked_add_signed(*by).and_then(char::from_u32).map(String::from);
    }
    let at = spread.binary_search_by_key(&letter, |row| row.0).ok()?;
    spread.get(at).map(|row| row.1.to_owned())
}

pub(crate) fn folded(text: &str) -> String {
    let fold = |letter: char| {
        found(letter, &FOLDED_MOVED, &FOLDED_SPREAD).unwrap_or_else(|| letter.to_lowercase().collect())
    };
    text.chars().map(fold).collect()
}

fn title(letter: char) -> String {
    found(letter, &TITLED_MOVED, &TITLED_SPREAD).unwrap_or_else(|| letter.to_uppercase().collect())
}

pub(crate) fn is_title(letter: char) -> bool {
    !letter.is_uppercase() && !letter.is_lowercase() && letter.to_lowercase().next() != Some(letter)
}

fn is_cased(letter: char) -> bool {
    letter.is_lowercase() || letter.is_uppercase() || is_title(letter)
}

fn joins(letter: char) -> bool {
    matches!(letter, '\'' | '.' | ':' | '\u{b7}' | '\u{2019}')
}

fn is_final(rest: &str) -> bool {
    !rest.chars().find(|letter| !joins(*letter)).is_some_and(is_cased)
}

pub(crate) fn titled(text: &str) -> String {
    let mut out = String::new();
    let mut inside = false;
    for (at, letter) in text.char_indices() {
        if !inside {
            out.push_str(&title(letter));
        } else if letter == '\u{3a3}' && is_final(text.get(at + 2..).unwrap_or_default()) {
            out.push('\u{3c2}');
        } else {
            out.extend(letter.to_lowercase());
        }
        inside = is_cased(letter);
    }
    out
}

pub(crate) fn capitalized(text: &str) -> String {
    let Some(first) = text.chars().next() else { return String::new() };
    let lower = text.to_lowercase();
    let skipped: usize = first.to_lowercase().map(char::len_utf8).sum();
    title(first) + lower.get(skipped..).unwrap_or_default()
}

pub(crate) fn swapped(text: &str) -> String {
    let mut out = String::new();
    let mut inside = false;
    for (at, letter) in text.char_indices() {
        if letter == '\u{3a3}' && inside && is_final(text.get(at + 2..).unwrap_or_default()) {
            out.push('\u{3c2}');
        } else if letter.is_uppercase() {
            out.extend(letter.to_lowercase());
        } else if letter.is_lowercase() {
            out.extend(letter.to_uppercase());
        } else {
            out.push(letter);
        }
        inside = is_cased(letter) || inside && joins(letter);
    }
    out
}
