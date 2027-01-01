pub const MISPLACED: [(&str, &str); 3] = [
    ("borrow", "`borrow[...]` is written around the whole result of a function, and nowhere else"),
    ("inout", "`inout[...]` is written around the whole type of a parameter, and nowhere else"),
    ("own", "`own[...]` is written around the whole type of a parameter, and nowhere else"),
];
