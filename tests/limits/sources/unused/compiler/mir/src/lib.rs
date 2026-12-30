pub struct Body {
    pub blocks: u32,
    pub spare: u32,
}

pub fn build() -> Body {
    Body { blocks: 1, spare: 2 }
}

pub fn nobody() {
    build();
}

pub(crate) enum Kind {
    Used,
    Never,
}

const KIND: Kind = Kind::Used;
