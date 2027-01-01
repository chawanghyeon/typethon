use types::syntax::diagnostics::{Span, large};
use types::syntax::{Binary, Compare, Literal, Unary};
use types::{ClassId, Classes, FuncId, HELD, Hold, Local, LocalId, Mode, Type, Value as Global};

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub struct BlockId(pub u32);

pub const LEFT: BlockId = BlockId(2);

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Root {
    Local(LocalId),
    Global(usize),
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Inside {
    Deref,
    Lent,
    Field(usize),
    Member(Type),
    Open(ClassId),
}

#[derive(Debug, Clone, PartialEq, Eq, PartialOrd, Ord)]
pub struct Place {
    pub root: Root,
    pub path: Vec<Inside>,
}

impl Place {
    pub fn local(local: LocalId) -> Self {
        Self { root: Root::Local(local), path: Vec::new() }
    }

    #[must_use]
    pub fn inside(mut self, step: Inside) -> Self {
        self.path.push(step);
        self
    }

    pub fn whole_local(&self) -> Option<LocalId> {
        match self.root {
            Root::Local(local) if self.path.is_empty() => Some(local),
            _ => None,
        }
    }
}

#[derive(Debug, Clone, PartialEq)]
pub enum Operand {
    Constant(Literal),
    Copy(Place),
    Move(Place),
    Peek(Place),
    Refer(Place, Mode),
}

#[derive(Debug, Clone)]
pub enum Value {
    Use(Operand),
    Unary(Unary, Operand),
    Binary(Binary, Operand, Operand),
    Compare(Compare, Operand, Operand),
    Convert(Operand),
    Make(Vec<Operand>),
    Wrap(Type, Operand),
    Widen(Type, Operand),
    Box(ClassId, Operand),
    Is(Place, Vec<Type>),
    IsClass(Place, ClassId),
    Raised(Vec<ClassId>),
    Take,
}

impl Value {
    pub(crate) fn operands_mut(&mut self) -> Vec<&mut Operand> {
        match self {
            Self::Use(of) | Self::Wrap(_, of) | Self::Widen(_, of) | Self::Box(_, of) => vec![of],
            Self::Make(parts) => parts.iter_mut().collect(),
            _ => Vec::new(),
        }
    }
}

#[derive(Debug, Clone)]
pub enum StepKind {
    Set(Place, Value),
    Checked { op: Binary, left: Operand, right: Operand, into: LocalId, failed: LocalId },
    Drop(Place),
    DropIf(Place, LocalId),
}

#[derive(Debug, Clone)]
pub struct Step {
    pub kind: StepKind,
    pub span: Span,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Callee {
    Direct(FuncId),
    Virtual(FuncId),
}

#[derive(Debug, Clone)]
pub enum End {
    Goto(BlockId),
    Branch(Operand, BlockId, BlockId),
    Call { callee: Callee, args: Vec<Operand>, into: Option<Place>, next: BlockId, unwind: BlockId },
    Raise(Operand, BlockId),
    Yield { value: Option<Operand>, next: BlockId, unwind: BlockId },
    Return,
    Resume,
    Never,
}

pub struct Block {
    pub steps: Vec<Step>,
    pub end: End,
    pub span: Span,
}

impl Block {
    pub fn next(&self) -> Vec<BlockId> {
        match &self.end {
            End::Goto(next) | End::Raise(_, next) => vec![*next],
            End::Call { next, unwind, .. } => vec![*next, *unwind],
            End::Yield { next, unwind, .. } => vec![*next, *unwind, LEFT],
            End::Branch(_, then, other) => vec![*then, *other],
            End::Return | End::Resume | End::Never => Vec::new(),
        }
    }
}

pub struct Body {
    pub id: FuncId,
    pub locals: Vec<Local>,
    pub params: Vec<Mode>,
    pub result: Type,
    pub gives: Option<Type>,
    pub lends: bool,
    pub answer: Option<LocalId>,
    pub blocks: Vec<Block>,
    pub reads: Vec<(Place, Span)>,
}

impl Body {
    pub fn read_at(&self, place: &Place, within: Span) -> Span {
        self.reads_at(place, within).min().unwrap_or(within)
    }

    pub fn given_at(&self, place: &Place, within: Span, is_later: bool) -> Span {
        let last = self.reads_at(place, within).max().filter(|_| is_later);
        last.unwrap_or_else(|| self.read_at(place, within))
    }

    fn reads_at(&self, place: &Place, within: Span) -> impl Iterator<Item = Span> {
        let is_inside = move |span: &Span| {
            span.file == within.file && within.start <= span.start && span.end <= within.end
        };
        self.reads.iter().filter(move |(read, span)| read == place && is_inside(span)).map(|(_, span)| *span)
    }

    pub fn hold(&self, local: LocalId) -> Hold {
        self.locals[large(local.0)].hold
    }

    fn lent_from(&self, held: LocalId) -> Option<Place> {
        let mut steps = self.blocks.iter().flat_map(|block| &block.steps);
        steps.find_map(|step| match &step.kind {
            StepKind::Set(into, Value::Use(Operand::Refer(from, _))) if into.whole_local() == Some(held) => {
                Some(from.clone())
            }
            _ => None,
        })
    }

    pub fn origin(&self, place: &Place) -> Place {
        let held = match place.root {
            Root::Local(local) if &*self.locals[large(local.0)].name == HELD => local,
            _ => return place.clone(),
        };
        let Some(from) = self.lent_from(held) else { return place.clone() };
        let rest = place.path.iter().skip(1).cloned();
        Place { root: from.root, path: from.path.iter().cloned().chain(rest).collect() }
    }

    pub fn kind(&self, place: &Place, classes: &Classes, globals: &[Global]) -> Type {
        kind_of(place, &self.locals, classes, globals)
    }
}

pub(crate) fn kind_of(place: &Place, locals: &[Local], classes: &Classes, globals: &[Global]) -> Type {
    let mut of = match place.root {
        Root::Local(local) => locals[large(local.0)].kind.clone(),
        Root::Global(at) => globals[at].kind.clone(),
    };
    for step in &place.path {
        of = match (step, &of) {
            (Inside::Lent, Type::Lent(inner) | Type::To(inner)) => (**inner).clone(),
            (Inside::Deref | Inside::Lent, _) => of,
            (Inside::Field(at), Type::Tuple(all)) => all[*at].clone(),
            (Inside::Field(at), _) => {
                of.class().map_or(Type::Unknown, |id| classes[id].fields[*at].kind.clone())
            }
            (Inside::Member(member), _) => member.clone(),
            (Inside::Open(id), _) => classes.bare(&Type::Class(*id, classes[*id].name.clone())),
        };
    }
    of
}
