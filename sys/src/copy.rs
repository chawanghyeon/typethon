#[inline]
unsafe fn ends<T>(to: *mut u8, from: *const u8, last: usize) {
    unsafe {
        let head = from.cast::<T>().read_unaligned();
        let tail = from.add(last).cast::<T>().read_unaligned();
        to.cast::<T>().write_unaligned(head);
        to.add(last).cast::<T>().write_unaligned(tail);
    }
}

#[inline]
pub(crate) unsafe fn copy(to: *mut u8, from: &[u8]) {
    let (start, long) = (from.as_ptr(), from.len());
    unsafe {
        match long {
            0 => {}
            1 => to.write(from[0]),
            2..=3 => ends::<u16>(to, start, long - 2),
            4..=7 => ends::<u32>(to, start, long - 4),
            8..=16 => ends::<u64>(to, start, long - 8),
            17..=32 => ends::<u128>(to, start, long - 16),
            _ => to.copy_from_nonoverlapping(start, long),
        }
    }
}
