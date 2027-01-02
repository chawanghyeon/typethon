use resolve::{Bound, Load};
use std::hash::{DefaultHasher, Hash, Hasher};
use types::syntax::diagnostics::{Span, large, small};
use types::syntax::{self as ast, ExprKind, Name, StmtKind};
use types::{ClassId, FuncId, Mode, ParamType, Type};

use crate::func::functions::Adapt;
use crate::func::nested::Nested;
use crate::func::signatures;
use crate::name::names::classes;
use crate::world::{LIBRARY, PROGRAM, World, in_program};
use crate::{Checked, Failed};

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum State {
    Waiting,
    Running,
    Done,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub enum Derive {
    Equal,
    Same,
    SameWithin(ClassId),
    Hash,
    Less,
    LessEq,
    Show,
    Text,
    Call,
    Name,
    Front,
    Number,
    Label,
    Part(u32),
    Value,
    Named,
    Find,
    Checked,
    Offer,
    Family,
    Fits,
    Sends,
    Reads,
}

#[derive(Clone, PartialEq, Eq, PartialOrd, Ord)]
pub enum Key {
    Function { unit: usize, at: usize, args: Vec<Type> },
    Method { owner: ClassId, home: usize, at: usize, args: Vec<Type> },
    Derived(Derive, Type),
    Nested { owner: FuncId, at: u32, kinds: Vec<Type> },
    Given { file: u32, at: u32, kinds: Vec<Type> },
    Adapter { owner: FuncId, class: ClassId },
    Stepped { owner: FuncId, at: usize, kind: Type },
}

#[derive(Clone, Default)]
pub struct Scope {
    pub unit: usize,
    pub vars: Vec<(Name, Type)>,
    pub own: Option<Type>,
}

impl Scope {
    pub fn in_program(&self) -> bool {
        in_program(self.unit)
    }
}

pub struct Func<'a> {
    pub scope: Scope,
    pub name: Name,
    pub symbol: Name,
    pub span: Span,
    pub decl: Option<&'a ast::Function>,
    pub body: &'a [ast::Stmt],
    pub derived: Option<(Derive, Type)>,
    pub home: Option<usize>,
    pub params: Option<Vec<ParamType>>,
    pub result: Option<Type>,
    pub lends: bool,
    pub state: State,
    pub passed: Vec<Vec<Type>>,
    pub around: Vec<Nested<'a>>,
    pub captured: usize,
    pub told: Vec<(Name, ast::Literal)>,
    pub is_met: bool,
    pub is_told: bool,
    pub is_broken: bool,
    pub is_vague: bool,
    pub adapts: Option<Adapt>,
    pub waits: bool,
    pub loads: Vec<Name>,
    pub asked: Option<Span>,
}

impl<'a> Func<'a> {
    pub fn new(scope: Scope, name: Name, span: Span) -> Self {
        Self {
            scope,
            symbol: name.clone(),
            name,
            span,
            decl: None,
            body: &[],
            derived: None,
            home: None,
            params: Some(Vec::new()),
            result: Some(Type::None),
            lends: false,
            state: State::Waiting,
            passed: Vec::new(),
            around: Vec::new(),
            captured: 0,
            told: Vec::new(),
            is_met: false,
            is_told: false,
            is_broken: false,
            is_vague: false,
            adapts: None,
            waits: false,
            loads: Vec::new(),
            asked: None,
        }
    }

    pub fn written(scope: Scope, decl: &'a ast::Function, span: Span) -> Self {
        let mut func = Self::new(scope, decl.name.clone(), span);
        func.decl = Some(decl);
        func.body = &decl.body;
        func.params = None;
        func.result = None;
        func.passed = vec![Vec::new(); decl.params.len()];
        func
    }

    pub fn is_written(&self) -> bool {
        self.scope.in_program() && self.decl.is_some_and(|decl| !decl.name.starts_with('<'))
    }

    pub fn is_whole(&self) -> bool {
        let is_open = self.scope.vars.iter().any(|(_, kind)| kind.is_unknown());
        !self.is_broken && !self.is_vague && !is_open
    }

    pub fn is_async(&self) -> bool {
        self.waits || self.decl.is_some_and(|decl| decl.is_async)
    }

    pub fn makes(&self) -> bool {
        self.home.is_some() && &*self.name == "__init__"
    }

    pub fn has(&self, exprs: &ast::Exprs, decorator: &str) -> bool {
        self.decl.is_some_and(|decl| has(exprs, &decl.decorators, decorator))
    }
}

pub const SHOWS: &str = "$show";

pub const NAMES: &str = "$name";

pub const FRONTS: &str = "$front";

pub const NUMBERS: &str = "$number";

pub const EQUALS: &str = "$equal";

pub fn has(exprs: &ast::Exprs, decorators: &[ast::ExprId], name: &str) -> bool {
    let is_it = |n: &Name| n.strip_suffix(name).is_some_and(|front| front.is_empty() || front.ends_with('.'));
    decorators.iter().any(|id| match &exprs[*id].kind {
        ExprKind::Name(n) => is_it(n),
        ExprKind::Call(call) => matches!(&exprs[call.callee].kind, ExprKind::Name(n) if is_it(n)),
        ExprKind::Attribute(_, n) => **n == *name,
        _ => false,
    })
}

pub fn told_by(exprs: &ast::Exprs, decorators: &[ast::ExprId], name: &str) -> Option<Name> {
    decorators.iter().find_map(|id| match &exprs[*id].kind {
        ExprKind::Call(call) if exprs[call.callee].name().is_some_and(|known| **known == *name) => {
            match &exprs[*call.args.first()?].kind {
                ExprKind::Literal(ast::Literal::Str(told)) => Some(told.clone()),
                _ => None,
            }
        }
        _ => None,
    })
}

impl<'a> World<'a> {
    pub fn declare_functions(&mut self) -> usize {
        for at in 0..self.units[PROGRAM].found.functions.len() {
            let (decl, span) = self.units[PROGRAM].found.functions[at];
            let scope = Scope::default();
            let id = self.push(
                Key::Function { unit: PROGRAM, at, args: Vec::new() },
                Func::written(scope, decl, span),
            );
            if !self.is_generic(0, decl) {
                signatures::collect(self, id);
            } else {
                self.func_mut(id).state = State::Done;
            }
        }
        self.funcs.len()
    }

    pub fn is_generic(&self, unit: usize, decl: &ast::Function) -> bool {
        !self.vars_of(unit, decl).is_empty()
    }

    pub fn vars_of(&self, unit: usize, decl: &ast::Function) -> Vec<Name> {
        let mut found: Vec<Name> = decl.vars.iter().map(|var| var.name.clone()).collect();
        let written = decl.params.iter().filter_map(|param| param.annotation).chain(decl.result);
        for id in written {
            self.vars_in(unit, id, &mut found);
        }
        found
    }

    pub(crate) fn vars_in(&self, unit: usize, id: ast::ExprId, found: &mut Vec<Name>) {
        let exprs = &self.units[unit].module.exprs;
        crate::read::flow::walk(exprs, id, &mut |id| {
            if let ExprKind::Name(name) = &exprs[id].kind
                && matches!(self.units[unit].found.bound(name), Some(Bound::Var(_)))
                && !found.contains(name)
            {
                found.push(name.clone());
            }
        });
    }

    fn symbol(&mut self, key: &Key, name: &str) -> Name {
        let listed = |all: &[Type]| all.iter().map(|one| format!("{one} ")).collect::<String>();
        let owner = |owner: &FuncId| self.funcs[large(owner.0)].symbol.clone();
        let about = match key {
            Key::Function { unit, args, .. } => format!("{unit} {}", listed(args)),
            Key::Method { owner, args, .. } => format!("{}.{}", self.classes[*owner].name, listed(args)),
            Key::Derived(how, of) => format!("{how:?} {of}"),
            Key::Given { file, at, kinds } => format!("{name}.{file}.{at}.{}", listed(kinds)),
            Key::Nested { owner: around, kinds, .. } => format!("{}.{}", owner(around), listed(kinds)),
            Key::Stepped { owner: around, at, kind } => format!("{} {at} {kind}", owner(around)),
            Key::Adapter { owner: around, class } => {
                format!("{} {}", owner(around), self.classes[*class].name)
            }
        };
        let mut hasher = DefaultHasher::new();
        about.hash(&mut hasher);
        let mut mark = hasher.finish();
        let name: String = name.chars().filter(|one| !matches!(one, '"' | '\\' | '\n')).collect();
        loop {
            let symbol = Name::from(format!("{name}.{mark:x}"));
            if self.symbols.insert(symbol.clone()) {
                return symbol;
            }
            mark = mark.wrapping_add(1);
        }
    }

    pub fn push(&mut self, key: Key, mut func: Func<'a>) -> FuncId {
        let id = FuncId(small(self.funcs.len()));
        func.asked = self.asking;
        func.symbol = self.symbol(&key, &func.name);
        self.made.insert(key, id);
        self.funcs.push(func);
        id
    }

    pub fn plain(&mut self, unit: usize, at: usize) -> Checked<FuncId> {
        self.instance(unit, at, Vec::new())
    }

    pub fn instance(&mut self, unit: usize, at: usize, args: Vec<Type>) -> Checked<FuncId> {
        let key = Key::Function { unit, at, args };
        if let Some(id) = self.made.get(&key) {
            return Ok(*id);
        }
        let Key::Function { args, .. } = &key else {
            return Err(Failed);
        };
        let (decl, span) = self.units[unit].found.functions[at];
        let vars = self.vars_of(unit, decl).into_iter().zip(args.iter().cloned()).collect();
        let id = self.push(key, Func::written(Scope { unit, vars, own: None }, decl, span));
        signatures::collect(self, id);
        Ok(id)
    }

    pub fn derived(&mut self, how: Derive, of: &Type) -> FuncId {
        self.derived_as(how, of, (None, Type::None))
    }

    pub fn derived_as(&mut self, how: Derive, of: &Type, (takes, gives): (Option<Type>, Type)) -> FuncId {
        let key = Key::Derived(how, of.clone());
        if let Some(id) = self.made.get(&key) {
            return *id;
        }
        let name = Name::from(format!("{how:?} {of}"));
        let mut func = Func::new(Scope { unit: LIBRARY, ..Scope::default() }, name, self.library_span());
        func.derived = Some((how, of.clone()));
        let param = |name: &str, kind: &Type, mode| ParamType {
            name: name.into(),
            kind: kind.clone(),
            mode,
            passing: ast::Passing::Position,
            default: None,
        };
        let left = param("left", takes.as_ref().unwrap_or(of), Mode::Read);
        let mut params = if matches!(how, Derive::Offer) { Vec::new() } else { vec![left] };
        match how {
            Derive::Same => {
                let wanted = of.class().map(|class| self.compares_with(class));
                params.push(param("right", &wanted.unwrap_or(Type::Unknown), Mode::Read));
            }
            Derive::SameWithin(class) => params.push(param("right", &self.type_of(class), Mode::Read)),
            Derive::Equal | Derive::Less | Derive::LessEq => params.push(param("right", of, Mode::Read)),
            Derive::Call => params = self.call_params(self.classes.bare(of), of).0,
            Derive::Show | Derive::Text => {
                let maker = self.library_type(classes::TEXT_MAKER);
                params.extend(maker.map(|maker| param("out", &maker, Mode::Change)));
            }
            Derive::Checked => {
                params
                    .extend(self.library_type(classes::FAULTS).map(|of| param("faults", &of, Mode::Change)));
            }
            _ => {}
        }
        func.params = Some(params);
        func.result = Some(match how {
            Derive::Equal | Derive::Less | Derive::LessEq => Type::Bool,
            Derive::Same | Derive::SameWithin(_) => Type::Bool,
            Derive::Hash | Derive::Number | Derive::Offer | Derive::Family => Type::Int,
            Derive::Name | Derive::Front => Type::Str,
            Derive::Call => self.call_params(self.classes.bare(of), of).1,
            Derive::Show | Derive::Text => Type::None,
            _ => gives,
        });
        let id = self.push(key, func);
        self.function(id);
        id
    }

    fn library_type(&mut self, name: &str) -> Option<Type> {
        let decl = self.library_class(name)?;
        Some(self.class_type(decl, Vec::new()))
    }

    fn library_span(&self) -> Span {
        Span { file: 1, start: 0, end: 0 }
    }

    pub fn start(&mut self) -> Option<FuncId> {
        let computed =
            |value: &crate::world::Global| self.units[value.unit].found.values[value.at].start.is_none();
        let runs = self.units[PROGRAM].found.loads.iter().any(|one| matches!(one, Load::Run(..)));
        if !runs && !self.sends_functions() && !self.values.iter().any(computed) {
            return None;
        }
        let func = Func::new(Scope::default(), "<module>".into(), self.input.program.span);
        let id = FuncId(small(self.funcs.len()));
        self.funcs.push(func);
        self.func_mut(id).state = State::Running;
        self.func_mut(id).symbol = "module.start".into();
        Some(id)
    }

    pub fn entry(&mut self) -> Option<FuncId> {
        let body = self.units.first().and_then(|unit| unit.found.guard)?;
        if !self.input.is_program {
            return None;
        }
        let mut func = Func::new(Scope::default(), "<module>".into(), self.input.program.span);
        func.body = body;
        func.symbol = "module.guard".into();
        let id = FuncId(small(self.funcs.len()));
        self.funcs.push(func);
        self.function(id);
        Some(id)
    }

    pub fn function(&mut self, id: FuncId) {
        let func = self.func_mut(id);
        if func.state != State::Waiting || func.params.is_none() {
            return;
        }
        func.state = State::Running;
        let is_asked = func.scope.in_program() || func.asked.is_some();
        let own = func.scope.own.clone().filter(|_| !is_asked);
        let asked = func.asked.filter(|_| !func.scope.in_program());
        let asked = asked.or_else(|| own.and_then(|own| self.program_class(&own)));
        let asking = std::mem::replace(&mut self.asking, asked);
        let before = self.errors.len();
        if !self.is_raw(id) {
            match (self.body)(self, id) {
                Some(done) => self.done.push(done),
                None => self.note_lost(id),
            }
        }
        self.asking = asking;
        if let Some(asked) = asked {
            self.told_where_asked(before, asked);
        }
        if self.func(id).around.is_empty() {
            self.last(before);
        }
        self.func_mut(id).state = State::Done;
    }

    fn note_lost(&mut self, id: FuncId) {
        let span = self.func(id).span;
        self.lost.get_or_insert(span);
    }

    fn told_where_asked(&mut self, before: usize, asked: Span) {
        let found = self.errors.split_off(before);
        let inside = found.iter().position(|error| !error.span.in_program());
        for (at, mut error) in found.into_iter().enumerate() {
            if !error.span.in_program() {
                (error.span, error.fix) = (asked, error.fix.filter(|fix| fix.edits.is_empty()));
            }
            if error.span != asked || inside == Some(at) {
                self.errors.push(error);
            }
        }
    }

    pub fn is_raw(&self, id: FuncId) -> bool {
        let func = self.func(id);
        let exprs = &self.units[func.scope.unit].module.exprs;
        let is_open = func.home.is_some_and(|home| self.is_protocol(home));
        !is_open
            && matches!(func.body, [ast::Stmt { kind: StmtKind::Expr(only), .. }]
            if !func.scope.in_program() && matches!(exprs[*only].kind, ExprKind::Ellipsis))
    }

    pub fn at_least_checked(&mut self, id: FuncId) -> &Func<'a> {
        self.function(id);
        &self.funcs[large(id.0)]
    }
}
