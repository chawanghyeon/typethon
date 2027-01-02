use resolve::Bound;
use types::syntax::diagnostics::{Code, Fix, Span, large};
use types::syntax::{self as ast, Literal, Name};
use types::{ClassId, ExprId, ExprKind, Hold, LocalId, Start, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};
use declare::name::names::classes;
use declare::world::in_program;

impl FnCx<'_, '_> {
    pub(crate) fn name(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        let made = self.named(name, span)?;
        let is_changed = match self.tree[made].kind {
            ExprKind::Local(local) => {
                self.changed_inside.contains(name)
                    || self.modes.get(large(local.0)) == Some(&types::Mode::Change)
            }
            _ => false,
        };
        let read = self.read(made);
        let of = self.of(read);
        Ok(if is_changed && of.is_register() { self.add(ExprKind::Copy(read), of, span) } else { read })
    }

    pub(crate) fn unknown_name(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        if self.world.absent(name, span) {
            return Err(Failed);
        }
        let (text, fix) = self.told_unknown(name, span);
        self.fail_near(Code::UnresolvedReference, span, text, fix)
    }

    pub(crate) fn named(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        if let Some(made) = self.constant_beside(name) {
            return Ok(made);
        }
        if self.reading.members.contains(&span.start) {
            return self.members_listed(name, span);
        }
        self.named_outside(name, span)
    }

    fn named_outside(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        if self.retyped.contains(name) {
            let text = format!("`{name}` has another type after the `match` above");
            let fix = Fix::help("give the captured value a name of its own");
            return self.fail_with(Code::InvalidAssignment, span, text, fix);
        }
        if let Some(local) = self.names.get(name).copied() {
            let kind = self.locals[large(local.0)].kind.clone();
            return if kind.is_unknown() {
                Err(Failed)
            } else {
                Ok(self.add(ExprKind::Local(local), kind, span))
            };
        }
        if self.nested_named(name).is_some() {
            return self.no_value(name, span);
        }
        if self.stored.contains(name) && !self.globals.contains(name) {
            return self.fail(Code::UnboundVariable, span, format!("`{name}` is used before it is assigned"));
        }
        if let Some(at) = self.module_value(name) {
            return self.global_value(name, at, span);
        }
        if self.world.units[self.scope.unit].found.is_failed(name) {
            return Err(Failed);
        }
        self.bound_outside(name, span)
    }

    fn bound_outside(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        match self.world.bound(self.scope.unit, name) {
            None => self.unknown_name(name, span),
            Some((_, Bound::Module(module))) if self.world.modules.contains_key(&module) => {
                let fix = Fix::help(format!("name what you need of it, as `{name}.NAME`"));
                self.fail_with(
                    Code::UnsupportedSyntax,
                    span,
                    format!("`{name}` is a module, not a value"),
                    fix,
                )
            }
            Some((_, Bound::Module(_) | Bound::From(..))) => Err(Failed),
            Some((home, Bound::Value(at))) => {
                self.global_value(name, self.world.units[home].values + at, span)
            }
            Some((unit, Bound::Function(at))) if self.has_mark((unit, at), "property") => {
                self.module_property((unit, at), span)
            }
            Some(_) => self.no_value(name, span),
        }
    }

    fn module_property(&mut self, (unit, at): (usize, usize), span: Span) -> Checked<ExprId> {
        let id = self.world.instance(unit, at, Vec::new())?;
        let result = self.result_of(id, span)?;
        Ok(self.called((id, false), Vec::new(), result, span))
    }

    pub(crate) fn global_value(&mut self, name: &Name, at: usize, span: Span) -> Checked<ExprId> {
        let is_beside = |until: usize| self.world.values[at].unit == self.world.values[until].unit;
        if at >= self.until && is_beside(self.until) {
            return self.read_early(name, span);
        }
        let value = &self.world.values[at];
        let written = &self.world.units[value.unit].found.values[value.at];
        if let (false, Some(start), Some(kind)) = (written.changes, &written.start, &value.kind)
            && *kind == declare::func::signatures::literal_type(start)
        {
            let start = start.clone();
            return self.literal(&start, span);
        }
        match value.kind.clone() {
            Some(Type::Unknown) => Err(Failed),
            Some(kind) => Ok(self.add(ExprKind::Global(at), kind, span)),
            None if let Some((span, built)) = self.world.loading.clone() => {
                let (by, does) = match built {
                    Some(built) => (format!("`{built}`"), format!("builds `{built}`")),
                    None => ("this statement".to_owned(), "runs it".to_owned()),
                };
                let text =
                    format!("`{name}` is defined below {by}, but CPython {does} when the module loads");
                let fix = Fix::help(format!("define `{name}` above it"));
                self.fail_with(Code::ForwardReference, span, text, fix)
            }
            None => {
                let text = format!("the type of `{name}` is not known here");
                let fix = Fix::help(format!("write its type where it is assigned, as `{name}: TYPE = ...`"));
                self.fail_with(Code::MissingAnnotation, span, text, fix)
            }
        }
    }

    fn read_early(&mut self, name: &Name, span: Span) -> Checked<ExprId> {
        let building = &self.world.values[self.until];
        let unit = &self.world.units[building.unit];
        let value = &unit.found.values[building.at];
        let is_built = !matches!(
            unit.module.exprs[value.written].kind,
            ast::ExprKind::Name(_) | ast::ExprKind::Binary(..) | ast::ExprKind::Unary(..)
        );
        let (ast::ExprKind::Name(built), true) = (&unit.module.exprs[value.target].kind, is_built) else {
            let text =
                "a module constant is built from literals, operators, tuples and earlier module constants";
            return self.fail(Code::InvalidConstant, span, text);
        };
        let text = format!(
            "`{name}` is defined below `{built}`, but CPython builds `{built}` when the module loads"
        );
        let fix = Fix::help(format!("define `{name}` above `{built}`"));
        self.fail_with(Code::ForwardReference, unit.module.exprs[value.written].span, text, fix)
    }

    pub(crate) fn module_value(&self, name: &str) -> Option<usize> {
        let unit = &self.world.units[self.scope.unit];
        unit.found.value(name).map(|at| unit.values + at)
    }

    pub(crate) fn of_module(&self, of: ast::ExprId, name: &Name) -> Option<(usize, Bound)> {
        self.world.member(self.module_written(of)?, name)
    }

    pub(crate) fn module_written(&self, of: ast::ExprId) -> Option<usize> {
        let root = ast::root_name(self.exprs, of).filter(|root| !self.is_variable(root));
        root.and_then(|_| self.world.module_at(self.scope.unit, of))
    }

    pub(crate) fn part_of_function(&self, of: ast::ExprId, name: &Name) -> Option<(usize, Bound)> {
        let (unit, bound) = match &self.exprs[of].kind {
            ast::ExprKind::Name(of) if !self.is_variable(of) => self.world.bound(self.scope.unit, of)?,
            ast::ExprKind::Attribute(of, name) => self.of_module(*of, name)?,
            _ => return None,
        };
        let Bound::Function(at) = bound else { return None };
        let whole = &self.world.units[unit].found.functions[at].0.name;
        self.world.bound(unit, &format!("{whole}__{name}")).filter(|(unit, _)| !in_program(*unit))
    }

    pub(crate) fn default(&mut self, start: &Start, span: Span) -> Checked<ExprId> {
        match start {
            Start::Literal(value) => self.literal(value, span),
            Start::Value(at) => {
                let kind = self.world.values[*at].kind.clone().ok_or(Failed)?;
                Ok(self.add(ExprKind::Global(*at), kind, span))
            }
        }
    }

    pub(crate) fn literal(&mut self, value: &Literal, span: Span) -> Checked<ExprId> {
        if *value == Literal::HugeInt {
            return self.fail(Code::IntegerOverflow, span, "this int does not fit in 64 bits");
        }
        if matches!(value, Literal::Bytes(_)) {
            let held = self.add(ExprKind::Literal(value.clone()), Type::Str, span);
            let decl = self.world.library_class(classes::BYTES).ok_or(Failed)?;
            return self.made_object(decl, vec![held], span);
        }
        let of = declare::func::signatures::literal_type(value);
        Ok(self.add(ExprKind::Literal(value.clone()), of, span))
    }

    pub(super) fn attribute(&mut self, of: ast::ExprId, name: &Name, span: Span) -> Checked<ExprId> {
        if let Some(held) = self.stop_read(of, name) {
            return self.name(&held, span);
        }
        if let Some(value) = self.asks_type(of)
            && let Some(made) = self.type_attribute(value, name, span)?
        {
            return Ok(made);
        }
        if &**name == "__name__" && self.is_exit_class(of) {
            return self.type_attribute(of, name, span)?.ok_or(Failed);
        }
        if let Some(made) = self.class_attribute(of, name, span)? {
            return Ok(made);
        }
        if let ast::ExprKind::Call(inner) = &self.exprs[of].kind
            && self.is_builtin(inner.callee, "super")
        {
            let empty = ast::Call { callee: of, args: Vec::new(), keywords: Vec::new() };
            return self.above(name, &empty, span);
        }
        if let Some(made) = self.module_part(of, name, span) {
            return made;
        }
        let made = self.iterating(of)?;
        self.attribute_of(made, name, span)
    }

    fn module_part(&mut self, of: ast::ExprId, name: &Name, span: Span) -> Option<Checked<ExprId>> {
        let module = self.module_written(of)?;
        match self.of_module(of, name) {
            Some((home, Bound::Value(at))) => {
                Some(self.global_value(name, self.world.units[home].values + at, span))
            }
            Some((unit, Bound::Function(at))) if self.has_mark((unit, at), "property") => {
                Some(self.module_property((unit, at), span))
            }
            Some(_) => None,
            None => Some(self.no_member(module, name, span)),
        }
    }

    pub(super) fn attribute_of(&mut self, made: ExprId, name: &Name, span: Span) -> Checked<ExprId> {
        if self.is_package(&self.of(made)) {
            return self.package_attribute(made, name, span);
        }
        if let Some(made) = self.member_attribute(made, name, span)? {
            return Ok(made);
        }
        if let Some(made) = self.part_of_number(made, name, span)? {
            return Ok(made);
        }
        let place = self.field(made, name, span)?;
        match place {
            Some(place) => {
                let place = self.read(place);
                Ok(self.counted_part(place))
            }
            None => self.property(made, name, span),
        }
    }

    pub(crate) fn set_through_class<T>(&mut self, class: ClassId, name: &Name, span: Span) -> Checked<T> {
        let class = &self.world.class_decls[self.world.infos[large(class.0)].decl].decl.name;
        let text = format!(
            "`{name}` is assigned through the first parameter of a class method, which in CPython gives the subclass it was called on a value of its own"
        );
        let help = Fix::help(format!("name the class whose value changes: `{class}.{name}`"));
        self.fail_with(Code::InvalidAssignment, span, text, help)
    }

    pub(crate) fn not_through_subclass(&mut self, own: &Name, name: &Name, span: Span) -> Checked<()> {
        if !self.class_called(own).is_some_and(|class| self.has_constant(class, name)) {
            return Ok(());
        }
        let text = format!(
            "an assignment to `{own}.{name}` gives `{own}` a value of its own in CPython, beside the one it inherits"
        );
        let help =
            format!("name the class that defines `{name}`, or write `{name}` in the body of `{own}` too");
        self.fail_with(Code::InvalidAssignment, span, text, Fix::help(help))
    }

    pub(crate) fn no_field_set<T>(&mut self, of: &Type, name: &Name, span: Span) -> Checked<T> {
        if of.class().is_some_and(|class| self.world.is_property(class, name)) {
            let text = format!("property `{name}` has no setter");
            return self.fail(Code::InvalidAssignment, span, text);
        }
        if let Some(class) = of.class().filter(|class| self.has_constant(*class, name)) {
            let is_member = self.world.is_members(self.world.infos[large(class.0)].decl);
            let text = if is_member {
                format!("the `{name}` of an enum member cannot be changed")
            } else {
                format!("`{name}` is a class constant, and no code assigns it")
            };
            return self.fail(Code::InvalidAssignment, span, text);
        }
        let is_enum =
            of.class().is_some_and(|class| self.world.is_members(self.world.infos[large(class.0)].decl));
        if is_enum && matches!(&**name, "value" | "name") {
            let text = format!("the `{name}` of an enum member cannot be changed");
            return self.fail(Code::InvalidAssignment, span, text);
        }
        let help = Fix::help(format!("assign `self.{name}` in `__init__` first"));
        self.fail_with(Code::UnresolvedAttribute, span, format!("`{of}` has no field `{name}`"), help)
    }

    pub(crate) fn field(&mut self, of: ExprId, name: &Name, span: Span) -> Checked<Option<ExprId>> {
        let kind = self.of(of);
        let Some(class) = kind.class() else {
            return Ok(None);
        };
        let fields = &self.world.classes[class].fields;
        let Some(at) = fields.iter().position(|field| field.name == *name) else {
            return Ok(None);
        };
        let kind = fields[at].kind.clone();
        if self.scope.in_program() && self.world.infos[large(class.0)].rules[at].is_inner {
            return Ok(None);
        }
        if kind.is_unknown() { Err(Failed) } else { Ok(Some(self.add(ExprKind::Field(of, at), kind, span))) }
    }

    fn property(&mut self, of: ExprId, name: &Name, span: Span) -> Checked<ExprId> {
        let kind = self.of(of);
        if let Type::Union(all) = &kind
            && all.contains(&Type::None)
        {
            return self.may_be_none(&format!("read `.{name}`"), of, span);
        }
        if kind == Type::None && self.maybe_none(of).is_some() {
            return self.is_none_here(of, span);
        }
        if self.is_open_union(&kind) {
            return self.by_member(of, span, |cx, one| cx.attribute_of(one, name, span));
        }
        if let Some(class) = kind.class()
            && let Some(read) = self.class_part(of, (class, name), span)?
        {
            return Ok(read);
        }
        self.unheld(of, name, span)
    }

    fn class_part(
        &mut self,
        of: ExprId,
        (class, name): (ClassId, &Name),
        span: Span,
    ) -> Checked<Option<ExprId>> {
        if let Some(value) = self.constant_read(of, class, name)? {
            return Ok(Some(value));
        }
        let Some(func) = self.world.method(class, name) else {
            return Ok(None);
        };
        if self.world.is_property(class, name) {
            return self.send(func, of, Vec::new(), span).map(Some);
        }
        if !self.world.func(func).scope.in_program() && self.scope.in_program() {
            return self.method_read(of, name, span);
        }
        self.unsupported("a method used as a value", span)
    }

    fn unheld(&mut self, of: ExprId, name: &Name, span: Span) -> Checked<ExprId> {
        let kind = self.of(of);
        let shown = kind.to_string();
        let holder = shown.split('[').next().unwrap_or(&shown);
        if self.scope.in_program() && self.owners(name).contains(&holder) {
            return self.method_read(of, name, span);
        }
        if &**name == "_fields"
            && let Some(names) = self.field_names(&kind, span)
        {
            return Ok(self.after_made(of, names, span));
        }
        let fix = self.key_written(&kind, name, span).or_else(|| self.world.near_member(&kind, name, span));
        self.fail_near(Code::UnresolvedAttribute, span, format!("`{kind}` has no field `{name}`"), fix)
    }

    pub(super) fn maybe_none(&self, held: ExprId) -> Option<Type> {
        let mut at = held;
        while let ExprKind::Member(inner) = self.tree[at].kind {
            at = inner;
        }
        let of = self.of(at);
        let is_maybe = of.members().len() > 1 && of.members().contains(&Type::None);
        let is_told = !self.of(held).members().contains(&Type::None);
        (is_maybe && !is_told).then_some(of)
    }

    pub(super) fn is_none_here<T>(&mut self, held: ExprId, span: Span) -> Checked<T> {
        if self.is_none_field(held) {
            return self.always_none(held, "use it", span);
        }
        let of = self.maybe_none(held).unwrap_or(Type::None);
        let fix = self.not_none(held, &of);
        self.fail_with(Code::OptionalValue, span, format!("this value is {of}"), fix)
    }

    fn not_none(&self, held: ExprId, of: &Type) -> Fix {
        if let Some(fix) = self.raising_form(held) {
            return fix;
        }
        let at = self.tree[held].span;
        let shown = self.world.input.sources.text(at);
        let help = || Fix::help(format!("test it first: `if {shown} is not None:`"));
        let rest = of.without(|one| *one == Type::None);
        self.world.not_none_before(at, self.world.classes.is_shared(&rest)).unwrap_or_else(help)
    }

    fn is_none_field(&self, of: ExprId) -> bool {
        self.of(of) == Type::None && self.spot(of).is_some_and(|spot| !spot.fields.is_empty())
    }

    fn always_none<T>(&mut self, of: ExprId, what: &str, span: Span) -> Checked<T> {
        let shown = self.world.input.sources.text(self.tree[of].span).to_owned();
        let text = format!("`{shown}` is always None here, so typethon cannot {what}");
        let fix = Fix::help(format!("give `{shown}` a value first, or read it before it becomes None"));
        self.fail_with(Code::OptionalValue, span, text, fix)
    }

    pub(crate) fn may_be_none<T>(&mut self, what: &str, of: ExprId, span: Span) -> Checked<T> {
        let shown = self.world.input.sources.text(self.tree[of].span).to_owned();
        if self.is_none_field(of) {
            return self.always_none(of, what, span);
        }
        let text = format!("`{shown}` may be None, so typethon cannot {what}");
        let fix = self.not_none(of, &self.of(of));
        self.fail_with(Code::OptionalValue, span, text, fix)
    }

    pub(super) fn subscript(&mut self, of: ast::ExprId, at: ast::ExprId, span: Span) -> Checked<ExprId> {
        if let Some(found) = self.enum_named(of) {
            return self.enum_found(found, at, true, span);
        }
        let made = self.expr(of)?;
        if let Some(all) = self.world.sides_of(&self.of(made)) {
            return self.tuple_item(made, &all, at, span);
        }
        if let Some(read) = self.key_read(made, at, span)? {
            return Ok(read);
        }
        self.item(made, at, span)
    }

    fn tuple_item(&mut self, of: ExprId, all: &[Type], at: ast::ExprId, span: Span) -> Checked<ExprId> {
        if let ast::ExprKind::Slice(ends) = &self.exprs[at].kind {
            return self.tuple_slice(of, all, ends, span);
        }
        let index = self.expr(at)?;
        let ExprKind::Literal(Literal::Int(n)) = self.tree[index].kind else {
            return self.picked(of, all, index, span);
        };
        let place =
            usize::try_from(n).or_else(|_| usize::try_from(n + i64::try_from(all.len()).unwrap_or(0)));
        match place.ok().and_then(|at| all.get(at).map(|kind| (at, kind))) {
            Some((at, kind)) => {
                let made = self.add(ExprKind::Field(of, at), kind.clone(), span);
                Ok(self.read(made))
            }
            None => {
                let text = format!("a tuple of {} item(s) has no item {n}", all.len());
                self.fail(Code::InvalidArguments, span, text)
            }
        }
    }

    pub(crate) fn is_borrowed(&self, local: LocalId) -> bool {
        self.locals[large(local.0)].hold == Hold::Ref
    }

    pub(crate) fn replaced_whole(&mut self, name: &Name, of: &Type, span: Span) -> Checked<()> {
        if !of.class().is_some_and(|class| self.world.classes[class].is_open) {
            return Ok(());
        }
        let text = format!(
            "inout `{name}` may be a subclass object the caller passed as `{of}`, so it changes field by field \
             and is not replaced whole"
        );
        let fix = Fix::help(format!("assign the fields of `{name}`"));
        self.fail_with(Code::InvalidAssignment, span, text, fix)
    }
}
