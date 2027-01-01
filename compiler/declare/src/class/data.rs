use types::syntax::diagnostics::large;
use types::syntax::{self as ast, ExprKind as Ast, Literal, Name};
use types::{ClassId, Field};

use crate::func::funcs::has;
use crate::world::World;

#[derive(Clone, Copy)]
pub struct Rule {
    pub home: usize,
    pub value: Option<ast::ExprId>,
    pub factory: Option<ast::ExprId>,
    pub is_given: bool,
    pub by_name: bool,
    pub shows: bool,
    pub compares: bool,
    pub is_inner: bool,
    pub may_lack: bool,
}

#[derive(Clone, Copy, Default)]
pub struct Data {
    pub equals: bool,
    pub shows: bool,
    pub orders: bool,
    pub is_frozen: bool,
    pub by_name: bool,
    pub is_record: bool,
    pub is_keyed: bool,
}

pub fn word(call: &ast::Call, name: &str) -> Option<ast::ExprId> {
    call.keywords.iter().find(|word| word.name.as_deref() == Some(name)).map(|word| word.value)
}

fn says(exprs: &ast::Exprs, call: &ast::Call, name: &str, other: bool) -> bool {
    match word(call, name).map(|id| &exprs[id].kind) {
        Some(Ast::Literal(Literal::Bool(yes))) => *yes,
        _ => other,
    }
}

impl Data {
    pub fn of(exprs: &ast::Exprs, decl: &ast::Class) -> Option<Self> {
        let is_record = |base: &ast::ExprId| match &exprs[*base].kind {
            Ast::Name(name) | Ast::Attribute(_, name) => &**name == "NamedTuple",
            _ => false,
        };
        if decl.bases.iter().any(is_record) {
            return Some(Self {
                equals: true,
                shows: true,
                orders: true,
                is_frozen: true,
                by_name: false,
                is_record: true,
                is_keyed: false,
            });
        }
        if !has(exprs, &decl.decorators, "dataclass") {
            return None;
        }
        let call = decl.decorators.iter().find_map(|id| match &exprs[*id].kind {
            Ast::Call(call) if has(exprs, &[call.callee], "dataclass") => Some(call),
            _ => None,
        });
        let plain = Self { equals: true, shows: true, ..Self::default() };
        Some(call.map_or(plain, |call| Self {
            equals: says(exprs, call, "eq", true),
            shows: says(exprs, call, "repr", true),
            orders: says(exprs, call, "order", false),
            is_frozen: says(exprs, call, "frozen", false),
            by_name: says(exprs, call, "kw_only", false),
            is_record: false,
            is_keyed: false,
        }))
    }
}

impl Rule {
    pub fn new(exprs: &ast::Exprs, home: usize, value: Option<ast::ExprId>, by_name: bool) -> Self {
        let mut rule = Self {
            home,
            value,
            factory: None,
            is_given: true,
            by_name,
            shows: true,
            compares: true,
            is_inner: false,
            may_lack: false,
        };
        if let Some(id) = value
            && let Ast::Call(call) = &exprs[id].kind
            && has(exprs, &[call.callee], "field")
        {
            rule.value = word(call, "default");
            rule.factory = word(call, "default_factory");
            rule.is_given = says(exprs, call, "init", true);
            rule.shows = says(exprs, call, "repr", true);
            rule.compares = says(exprs, call, "compare", true);
            rule.by_name = says(exprs, call, "kw_only", by_name);
        }
        rule
    }

    pub fn beside(self) -> Self {
        Self { is_given: false, shows: false, compares: false, ..self }
    }

    pub fn has_default(&self) -> bool {
        self.value.is_some() || self.factory.is_some()
    }
}

pub struct Shape {
    pub name: Name,
    pub fields: Vec<Field>,
    pub rules: Vec<Rule>,
}

impl World<'_> {
    pub fn shape_of(&self, class: ClassId) -> Shape {
        let known = &self.classes[class];
        let rules = self.infos[large(class.0)].rules.clone();
        Shape { name: known.name.clone(), fields: known.fields.clone(), rules }
    }
}
