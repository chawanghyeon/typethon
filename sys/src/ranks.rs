use crate::copy::copy;
use crate::state::State;

type Rank = (i64, i64);

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_text_rank(start: *const u8, long: usize, word: usize) -> i64 {
    let bytes = unsafe { std::slice::from_raw_parts(start, long) };
    let rest = bytes.get(word * 8..).unwrap_or_default();
    let first = rest.first_chunk().copied().unwrap_or_else(|| {
        let mut short = [0; 8];
        unsafe { copy(short.as_mut_ptr(), rest) };
        short
    });
    i64::from_be_bytes(first) ^ i64::MIN
}

type Counts = [[usize; 256]; 8];

#[inline]
fn digit(rank: &Rank, at: usize, turned: i64) -> usize {
    usize::from((rank.0 ^ turned).to_le_bytes()[at])
}

fn counted(ranks: &[Rank], turned: i64) -> Counts {
    let mut counts = [[0; 256]; 8];
    for rank in ranks {
        for (at, count) in counts.iter_mut().enumerate() {
            count[digit(rank, at, turned)] += 1;
        }
    }
    counts
}

fn arrange(from: &[Rank], to: &mut [Rank], starts: &mut [usize; 256], how: (usize, i64)) {
    let mut before = 0;
    for start in &mut *starts {
        before += std::mem::replace(start, before);
    }
    for rank in from {
        let start = &mut starts[digit(rank, how.0, how.1)];
        to[*start] = *rank;
        *start += 1;
    }
}

fn spread(ranks: &mut [Rank], turned: i64) -> bool {
    const FEW: usize = 64;
    if ranks.len() < FEW {
        return false;
    }
    let mut counts = counted(ranks, turned);
    let varied = |at: &usize| counts[*at][digit(&ranks[0], *at, turned)] != ranks.len();
    let passes: Vec<_> = (0..counts.len()).filter(varied).collect();
    if ranks.len() >> (passes.len() + 4) == 0 {
        return false;
    }
    let mut spare = ranks.to_vec();
    for (turn, at) in passes.iter().enumerate() {
        let (from, to) =
            if turn % 2 == 0 { (&mut *ranks, &mut spare[..]) } else { (&mut spare[..], &mut *ranks) };
        arrange(from, to, &mut counts[*at], (*at, turned));
    }
    if passes.len() % 2 == 1 {
        ranks.copy_from_slice(&spare);
    }
    true
}

fn sorted(ranks: &mut [Rank], turned: i64) {
    if !ranks.is_sorted_by_key(|rank| rank.0 ^ turned) && !spread(ranks, turned ^ i64::MIN) {
        ranks.sort_by_key(|rank| rank.0 ^ turned);
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sort_ranks(_: &mut State, ranks: *mut Rank, count: i64, reverse: bool) -> bool {
    let count = usize::try_from(count).unwrap_or(0);
    if count > 1 {
        let ranks = unsafe { std::slice::from_raw_parts_mut(ranks, count) };
        sorted(ranks, if reverse { -1 } else { 0 });
    }
    false
}
