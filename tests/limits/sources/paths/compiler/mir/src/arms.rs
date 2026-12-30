fn table(a: u32) -> u32 {
    match a {
        0 => 0,
        1 => 1,
        2 => 2,
        3 => 3,
        4 => 4,
        5 => 5,
        6 => 6,
        7 => 7,
        8 => 8,
        9 => 9,
        10 => 10,
        11 => 11,
        _ => 0,
    }
}

fn arms(a: u32) -> u32 {
    match a {
        0 => {
            let b = a + 0;
            b
        }
        1 => {
            let b = a + 1;
            b
        }
        2 => {
            let b = a + 2;
            b
        }
        3 => {
            let b = a + 3;
            b
        }
        4 => {
            let b = a + 4;
            b
        }
        5 => {
            let b = a + 5;
            b
        }
        6 => {
            let b = a + 6;
            b
        }
        7 => {
            let b = a + 7;
            b
        }
        8 => {
            let b = a + 8;
            b
        }
        9 => {
            let b = a + 9;
            b
        }
        10 => {
            let b = a + 10;
            b
        }
        _ => 0,
    }
}

fn tests(a: bool, b: bool) -> bool {
    a && b || a && b || a && b || a && b || a && b || a
}
