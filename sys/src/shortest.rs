const LIMBS: usize = 19;
const LEAST: i64 = -324;
const ROWS: usize = 617;

type Big = [u64; LIMBS];

#[inline]
const fn low(wide: u128) -> u64 {
    (wide & 0xffff_ffff_ffff_ffff) as u64
}

const fn ten_times(mut big: Big) -> Big {
    let (mut at, mut carry) = (0, 0);
    while at < LIMBS {
        let made = big[at] as u128 * 10 + carry;
        big[at] = low(made);
        carry = made >> 64;
        at += 1;
    }
    big
}

const fn tenth(mut big: Big) -> Big {
    let (mut at, mut left) = (LIMBS, 0);
    while at > 0 {
        at -= 1;
        let whole = (left << 64) | big[at] as u128;
        big[at] = low(whole / 10);
        left = whole % 10;
    }
    big
}

const fn row(big: &Big) -> [u64; 2] {
    let mut at = LIMBS - 1;
    while big[at] == 0 {
        at -= 1;
    }
    let next = if at > 0 { big[at - 1] } else { 0 };
    let last = if at > 1 { big[at - 2] } else { 0 };
    let empty = big[at].leading_zeros();
    let wide = ((big[at] as u128) << 64) | next as u128;
    let made = (((wide << empty) | (((last as u128) << empty) >> 64)) >> 2) + 1;
    [low(made >> 63), low(made) & (u64::MAX >> 1)]
}

static POWERS: [[u64; 2]; ROWS] = {
    let mut rows = [[0; 2]; ROWS];
    let mut big = [0; LIMBS];
    big[0] = 1;
    let mut at = 325;
    while at > 0 {
        at -= 1;
        rows[at] = row(&big);
        big = ten_times(big);
    }
    big = [0; LIMBS];
    big[LIMBS - 1] = 1;
    at = 325;
    while at < ROWS {
        big = tenth(big);
        rows[at] = row(&big);
        at += 1;
    }
    rows
};

#[inline]
fn rounded(power: &[u64; 2], size: u64) -> u64 {
    let high = low((u128::from(power[1]) * u128::from(size)) >> 64);
    let wide = u128::from(power[0]) * u128::from(size);
    let middle = (low(wide) >> 1) + high;
    let is_rest = middle & (u64::MAX >> 1) != 0;
    (low(wide >> 64) + (middle >> 63)) | u64::from(is_rest)
}

fn chosen(power: &[u64; 2], sides: [u64; 3], odd: u64) -> u64 {
    let [least, size, most] = sides.map(|side| rounded(power, side));
    let fits = |low: u64, high: u64| (least + odd <= low << 2, (high << 2) + odd <= most);
    let one = size >> 2;
    let ten = one / 10 * 10;
    match fits(ten, ten + 10) {
        (true, false) => return ten,
        (false, true) => return ten + 10,
        _ => {}
    }
    let middle = (2 * one + 1) << 1;
    match fits(one, one + 1) {
        (true, false) => one,
        (false, true) => one + 1,
        _ if size < middle || (size == middle && one & 1 == 0) => one,
        _ => one + 1,
    }
}

pub(crate) fn shortest(value: f64) -> Option<(u64, i64)> {
    let bits = value.to_bits() & (u64::MAX >> 1);
    let power = i64::try_from(bits >> 52).ok()? - 1075;
    if power == -1075 {
        return None;
    }
    let size = (bits & ((1 << 52) - 1)) | (1 << 52);
    let is_edge = size == 1 << 52;
    let tens = (power * 661_971_961_083 - if is_edge { 274_743_187_321 } else { 0 }) >> 41;
    let turn = power + ((-tens * 913_124_641_741) >> 38) + 2;
    let sides = [(size << 2) - if is_edge { 1 } else { 2 }, size << 2, (size << 2) + 2];
    let row = POWERS.get(usize::try_from(tens - LEAST).ok()?)?;
    let mut made = chosen(row, sides.map(|side| side << turn), size & 1);
    let mut tens = tens;
    while made.is_multiple_of(10) {
        made /= 10;
        tens += 1;
    }
    Some((made, tens))
}
