use crate::shortest::shortest;

const PAIRS: &[u8; 200] = b"0001020304050607080910111213141516171819\
2021222324252627282930313233343536373839404142434445464748495051525354555657585960616263646566676869\
707172737475767778798081828384858687888990919293949596979899";

const TENS: [u64; 20] = {
    let mut tens = [1; 20];
    let mut at = 1;
    while at < tens.len() {
        tens[at] = tens[at - 1] * 10;
        at += 1;
    }
    tens
};

#[inline]
fn size(number: u64) -> usize {
    usize::try_from(number).unwrap_or(0)
}

#[inline]
pub(crate) fn count(number: u64) -> usize {
    number.checked_ilog10().map_or(1, |power| size(power.into()) + 1)
}

pub(crate) struct Place(*mut u8);

impl Place {
    #[inline]
    pub(crate) unsafe fn at(start: *mut u8) -> Self {
        Self(start)
    }

    #[inline]
    pub(crate) fn byte(&mut self, byte: u8) {
        unsafe { self.0.write(byte) };
        self.0 = self.0.wrapping_add(1);
    }

    #[inline]
    pub(crate) fn fill(&mut self, byte: u8, count: usize) {
        for _ in 0..count {
            self.byte(byte);
        }
    }

    #[inline]
    pub(crate) fn digits(&mut self, mut number: u64, count: usize) {
        let mut at = count;
        while at >= 2 {
            at -= 2;
            let pair = size(number % 100) * 2;
            number /= 100;
            unsafe { self.0.add(at).copy_from_nonoverlapping(PAIRS.as_ptr().add(pair), 2) };
        }
        if at == 1 {
            unsafe { self.0.write(PAIRS[size(number % 10) * 2 + 1]) };
        }
        self.0 = self.0.wrapping_add(count);
    }

    #[inline]
    pub(crate) fn split(&mut self, number: u64, (whole, part): (usize, usize)) {
        let scale = TENS[part];
        self.digits(number / scale, whole);
        self.byte(b'.');
        self.digits(number % scale, part);
    }

    pub(crate) fn float(&mut self, value: f64) -> bool {
        let Some((made, tens)) = Some(value).filter(|value| value.is_finite()).and_then(shortest) else {
            return false;
        };
        let long = count(made);
        let before = tens + i64::try_from(long).unwrap_or(0);
        if !(-3..=16).contains(&before) {
            return false;
        }
        if value.is_sign_negative() {
            self.byte(b'-');
        }
        if before <= 0 {
            self.fill(b'0', 1);
            self.byte(b'.');
            self.fill(b'0', size(before.unsigned_abs()));
            self.digits(made, long);
        } else if tens < 0 {
            self.split(made, (size(before.unsigned_abs()), size(tens.unsigned_abs())));
        } else {
            self.digits(made, long);
            self.fill(b'0', size(tens.unsigned_abs()));
            self.byte(b'.');
            self.byte(b'0');
        }
        true
    }

    #[inline]
    pub(crate) fn since(&self, start: *const u8) -> i64 {
        i64::try_from(self.0.addr() - start.addr()).unwrap_or(-1)
    }
}
