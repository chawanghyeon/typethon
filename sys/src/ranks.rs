use crate::state::State;

type Rank = (i64, i64, i64);

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_text_rank(start: *const u8, long: usize, word: usize) -> i64 {
    let bytes = unsafe { std::slice::from_raw_parts(start, long) };
    let mut first = [0; 8];
    for (into, byte) in first.iter_mut().zip(bytes.iter().skip(word * 8)) {
        *into = *byte;
    }
    i64::from_be_bytes(first) ^ i64::MIN
}

fn sorted(ranks: &mut [Rank], one_word: bool, turned: i64) {
    if one_word {
        ranks.sort_by_key(|rank| rank.0 ^ turned);
    } else {
        ranks.sort_by_key(|rank| (rank.0 ^ turned, rank.1 ^ turned));
    }
}

#[unsafe(no_mangle)]
unsafe extern "C" fn tt_sort_ranks(
    _: &mut State,
    ranks: *mut Rank,
    count: i64,
    one_word: bool,
    reverse: bool,
) -> bool {
    let count = usize::try_from(count).unwrap_or(0);
    if count > 1 {
        let ranks = unsafe { std::slice::from_raw_parts_mut(ranks, count) };
        sorted(ranks, one_word, if reverse { -1 } else { 0 });
    }
    false
}
