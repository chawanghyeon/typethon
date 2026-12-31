use types::syntax::diagnostics::{Code, Fix, Span, large, small};
use types::syntax::{self as ast, Many, Name, StmtKind as Written};
use types::{ClassId, ExprId, ExprKind, Field, Type};

use crate::context::FnCx;
use crate::displays::Step;
use crate::world::World;
use crate::{Checked, Failed};

const TOLD: &str = "DataField";

impl World<'_> {
    pub(crate) fn data_home(&self, of: &Type) -> Option<ClassId> {
        let mut at = of.class();
        while let Some(class) = at {
            if let Some(data) = self.infos[large(class.0)].data {
                return (!data.is_record).then_some(class);
            }
            at = self.classes[class].base;
        }
        None
    }

    pub(crate) fn order_home(&self, of: &Type) -> Option<ClassId> {
        let mut at = of.class();
        while let Some(class) = at {
            if self.infos[large(class.0)].data.is_some_and(|data| data.orders) {
                return Some(class);
            }
            at = self.classes[class].base;
        }
        None
    }

    pub(crate) fn never_ordered(&self, of: &Type, how: &str) -> bool {
        let has = |name: &str| of.class().is_some_and(|class| self.find_method(class, name).is_some());
        self.order_home(of).is_none() && has("__lt__") && !has(how) && !has("__ge__")
    }

    fn told_in_body(&self, class: ClassId) -> Vec<Name> {
        let mut found: Vec<Name> = Vec::new();
        for home in self.lineage(self.infos[large(class.0)].decl).into_iter().rev() {
            let class = &self.class_decls[home];
            let exprs = &self.units[class.unit].module.exprs;
            for stmt in class.decl.body.iter().filter(|_| !class.decl.decorators.is_empty()) {
                if let Written::Annotated { target, .. } = &stmt.kind
                    && let Some(name) = exprs[*target].name().filter(|name| !found.contains(name))
                {
                    found.push(name.clone());
                }
            }
        }
        found
    }
}

impl FnCx<'_, '_> {
    pub(crate) fn by_class(
        &mut self,
        made: ExprId,
        span: Span,
        mut each: impl FnMut(&mut Self, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        let of = self.of(made);
        let own = of.class().ok_or(Failed)?;
        let home = self.world.data_home(&of);
        let all = (0..self.world.infos.len()).map(|at| ClassId(small(at)));
        let mut below: Vec<ClassId> = all
            .filter(|one| self.exact_class(made).is_none() && self.world.classes.is_below(*one, own))
            .filter(|one| self.world.data_home(&self.world.own_type(*one)) != home)
            .collect();
        let depth = |one: &ClassId| self.world.lineage(self.world.infos[large(one.0)].decl).len();
        below.sort_by_key(depth);
        if below.is_empty() {
            return each(self, made);
        }
        let (local, read) = self.lent(made);
        let starts = self.starts(local, made);
        let mut whole = each(self, read)?;
        for one in below {
            let of = self.world.own_type(one);
            let seen = self.seen_as(read, of);
            let value = each(self, seen)?;
            whole = self.when_class((read, one), value, whole, span)?;
        }
        Ok(self.blocked(vec![starts], whole, span))
    }

    pub(crate) fn when_class(
        &mut self,
        (read, class): (ExprId, ClassId),
        value: ExprId,
        rest: ExprId,
        span: Span,
    ) -> Checked<ExprId> {
        let joined = self.one_type(&self.of(value), &self.of(rest), span)?;
        let value = self.fitted(value, &joined).ok_or(Failed)?;
        let rest = self.fitted(rest, &joined).ok_or(Failed)?;
        let is = self.add(ExprKind::IsClass(read, class), Type::Bool, span);
        Ok(self.add(ExprKind::Choice(is, value, rest), joined, span))
    }

    fn told_fields(&mut self, names: &[Name], span: Span) -> Checked<Vec<ExprId>> {
        let decl = self.world.library_class(TOLD).ok_or(Failed)?;
        let class = self.world.class_type(decl, Vec::new()).class().ok_or(Failed)?;
        let mut all = Vec::new();
        for name in names {
            let text = self.text_literal(name, span);
            all.push(self.made_of(class, vec![text], span)?);
        }
        Ok(all)
    }

    fn fields_told(&mut self, of: &Type, span: Span) -> Checked<ExprId> {
        let Some(class) = self.world.data_home(of) else {
            let text = "must be called with a dataclass type or instance";
            return self.fail(Code::InvalidArgumentType, span, text);
        };
        let names: Vec<Name> =
            self.world.classes[class].fields.iter().map(|field| field.name.clone()).collect();
        let all = self.told_fields(&names, span)?;
        Ok(self.tuple_made(all, span))
    }

    pub(crate) fn class_meant(&mut self, id: ast::ExprId) -> Option<ClassId> {
        let decl = self.class_at(id)?;
        let is_whole = self.world.class_vars(decl).is_empty();
        is_whole.then(|| self.world.class(decl, Vec::new()))
    }

    pub(crate) fn fields_call(&mut self, of: ast::ExprId, span: Span) -> Checked<ExprId> {
        if let Some(class) = self.class_meant(of) {
            return self.fields_told(&self.world.own_type(class), span);
        }
        let made = self.expr(of)?;
        self.by_class(made, span, |cx, one| {
            let told = cx.fields_told(&cx.of(one), span)?;
            Ok(cx.after_made(one, told, span))
        })
    }

    pub(crate) fn field_table(&mut self, of: &Type, span: Span) -> Checked<ExprId> {
        let class = self.world.data_home(of).ok_or(Failed)?;
        let names = self.world.told_in_body(class);
        let all = self.told_fields(&names, span)?;
        let mut steps = Vec::new();
        for (name, value) in names.iter().zip(&all) {
            let key = self.text_literal(name, span);
            steps.push(Step::of(key).beside(*value));
        }
        let held = all.first().map(|one| vec![Type::Str, self.of(*one)]).unwrap_or_default();
        self.filled(Many::Dict, steps, held, span)
    }

    pub(crate) fn dict_call(&mut self, of: ast::ExprId, span: Span) -> Checked<ExprId> {
        let made = self.expr(of)?;
        if self.world.data_home(&self.of(made)).is_none() {
            let text = format!("`asdict` of {}: it takes a dataclass object", self.of(made));
            return self.no_tree(text, self.exprs[of].span);
        }
        let asked = self.exprs[of].span;
        self.by_class(made, span, |cx, one| cx.dict_of(one, asked))
    }

    fn no_tree(&mut self, text: String, span: Span) -> Checked<ExprId> {
        let help = "pass a dataclass whose fields are numbers, texts, enums, dates, `Decimal`, `UUID`, `Path`, tuples, lists, dicts and such dataclasses, or write the dict out, as `{\"name\": x.name, \"tags\": sorted(x.tags)}`";
        self.fail_with(Code::InvalidArgumentType, span, text, Fix::help(help))
    }

    fn dict_of(&mut self, made: ExprId, span: Span) -> Checked<ExprId> {
        let class = self.world.data_home(&self.of(made)).ok_or(Failed)?;
        let fields = self.world.classes[class].fields.clone();
        let any = self.world.any_type()?;
        self.table_of_fields(made, (&fields, any), span, |cx, value| cx.tree_of((value, class), span))
    }

    pub(crate) fn table_of_fields(
        &mut self,
        made: ExprId,
        (fields, held): (&[Field], Type),
        span: Span,
        each: impl Fn(&mut Self, ExprId) -> Checked<ExprId>,
    ) -> Checked<ExprId> {
        let (local, read) = self.lent(made);
        let starts = self.starts(local, made);
        let mut steps = Vec::new();
        for (at, field) in fields.iter().enumerate() {
            let key = self.text_literal(&field.name, span);
            let value = self.add(ExprKind::Field(read, at), field.kind.clone(), span);
            let value = each(self, value)?;
            steps.push(Step::of(key).beside(value));
        }
        let dict = self.filled(Many::Dict, steps, vec![Type::Str, held], span)?;
        Ok(self.blocked(vec![starts], dict, span))
    }

    fn tree_of(&mut self, (made, class): (ExprId, ClassId), span: Span) -> Checked<ExprId> {
        let of = self.of(made);
        if matches!(of, Type::Union(_)) {
            return self.by_member(made, span, |cx, one| cx.tree_of((one, class), span));
        }
        let table = match self.world.args_as(&of, "list") {
            _ if self.world.data_home(&of).is_some() => {
                Some(self.by_class(made, span, |cx, one| cx.dict_of(one, span))?)
            }
            Some(args) if args.first().is_some_and(|item| !self.is_plain_tree(item)) => {
                let source = self.object_source(made, span)?;
                let step = self.step_of(source, span);
                let item = self.tree_of((step.only()?, class), span)?;
                Some(self.gathered(Many::List, step.giving(item), None, span)?)
            }
            _ => None,
        };
        let found = match table {
            Some(table) => self.any_from(table),
            None if self.is_plain_tree(&of) => self.any_from(made),
            None => None,
        };
        match found {
            Some(found) => Ok(found),
            None => self.no_tree_of(class, &of, span),
        }
    }

    fn no_tree_of(&mut self, class: ClassId, of: &Type, span: Span) -> Checked<ExprId> {
        if self.world.args_as(of, "set").is_none() {
            return self.unsupported(&format!("`asdict` of a field that is {of}"), span);
        }
        let shown = &self.world.infos[large(class.0)].shown;
        let text = format!(
            "`asdict` of {shown}: the dict it gives is an `Any`, which does not hold a value of type {of}"
        );
        self.no_tree(text, span)
    }

    fn is_plain_tree(&self, of: &Type) -> bool {
        match of {
            Type::Union(all) | Type::Tuple(all) => all.iter().all(|one| self.is_plain_tree(one)),
            Type::Class(..) | Type::Bare(..) => {
                let many =
                    ["list", "dict", "tuple"].into_iter().find_map(|name| self.world.args_as(of, name));
                many.is_some_and(|args| args.iter().all(|one| self.is_plain_tree(one)))
                    || self.world.is_any(of)
            }
            Type::Part(_) => false,
            _ => self.world.goes_into_any(of),
        }
    }
}
