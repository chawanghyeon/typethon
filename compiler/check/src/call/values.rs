use types::syntax::Name;
use types::syntax::diagnostics::large;
use types::{ClassId, ExprId, ExprKind, Type};

use crate::call::objects::{Parts, Shown};
use crate::context::FnCx;
use crate::expr::displays::Step;
use crate::{Checked, Failed};
use declare::class::enums::Members;
use declare::func::funcs::Derive;
use declare::name::names::functions;

impl FnCx<'_, '_> {
    pub(crate) fn value_shown(&mut self, made: ExprId) -> Option<ExprId> {
        let (of, span) = (self.of(made), self.tree[made].span);
        let class = self.world.crosses_as_value(&of)?;
        let number = self.object_number(class, span);
        if let Some(members) = self.world.members_of(class) {
            let value = if members.is_bits {
                self.add(ExprKind::Field(made, 0), Type::Int, span)
            } else {
                self.member_attribute(made, "value", span).ok()??
            };
            let value = self.package_shown(value)?;
            let list = self.packages_listed(vec![Step::of(value)], span).ok()?;
            return self.library(functions::OUTSIDE_RECORD, vec![number, list], span).ok();
        }
        let (local, read) = self.lent(made);
        let start = self.starts(local, made);
        let mut steps = Vec::new();
        for part in self.fields_of(read, &self.kinds_of(class), span) {
            steps.push(Step::of(self.package_shown(part)?));
        }
        let list = self.packages_listed(steps, span).ok()?;
        let whole = self.library(functions::OUTSIDE_RECORD, vec![number, list], span).ok()?;
        Some(self.blocked(vec![start], whole, span))
    }

    fn kinds_of(&self, class: ClassId) -> Vec<Type> {
        self.world.classes[class].fields.iter().map(|field| field.kind.clone()).collect()
    }

    pub(crate) fn value_read(&mut self, made: ExprId, of: &Type) -> Option<ExprId> {
        let class = self.world.crosses_as_value(of)?;
        let span = self.tree[made].span;
        let (number, own) = (self.object_number(class, span), self.world.own_type(class));
        let title = self.world.classes[class].name.clone();
        let title = self.text_literal(&title, span);
        if let Some(members) = self.world.members_of(class) {
            let value = self.library(functions::OUTSIDE_VALUE, vec![made, number, title], span).ok()?;
            if members.is_bits {
                let value = self.typed_from(value, &Type::Int)?;
                return Some(self.add(ExprKind::Make(vec![value]), own, span));
            }
            let takes = self.value_type(&members, span).ok()?;
            let value = self.typed_from(value, &takes)?;
            let func = self.world.derived_as(Derive::Find, &own, (Some(takes), own.clone()));
            return Some(self.add(ExprKind::Call(func, vec![value]), own, span));
        }
        let all = self.kinds_of(class);
        let count = self.literal_int(i64::try_from(all.len()).ok()?, span);
        let list = self.library(functions::OUTSIDE_PARTS, vec![made, number, count, title], span).ok()?;
        self.parts_made(list, (&all, own), |cx, part, (_, one)| cx.typed_from(part, one))
    }

    pub(super) fn value_whole(&mut self, shown: &Shown, parts: &mut Parts) -> Checked<Option<String>> {
        let class = shown.class;
        if let Some(members) = self.world.members_of(class) {
            self.members_told(shown, &members, parts)?;
            return Ok(Some(self.enum_bases(class)));
        }
        if self.world.crosses_as_value(&self.world.own_type(class)).is_none() {
            return Ok(None);
        }
        let shape = self.world.shape_of(class);
        for (field, rule) in shape.fields.iter().zip(&shape.rules) {
            self.field_told(shown, field, parts)?;
            if rule.has_default() {
                let made = self.field_default(class, *rule, &field.kind)?;
                let made = self.package_shown(made).ok_or(Failed)?;
                parts.tell(format!("member {}", field.name), made);
            }
        }
        Ok(Some("record".to_owned()))
    }

    fn members_told(&mut self, shown: &Shown, members: &Members, parts: &mut Parts) -> Checked<()> {
        for (at, (name, _)) in members.all.iter().enumerate() {
            let value = self.held_value(members, at, shown.span)?;
            self.member_told((name, value), parts)?;
        }
        for (name, at) in &members.aliases {
            let value = self.held_value(members, *at, shown.span)?;
            self.member_told((name, value), parts)?;
        }
        Ok(())
    }

    fn member_told(&mut self, (name, value): (&Name, ExprId), parts: &mut Parts) -> Checked<()> {
        let value = self.as_package(value)?;
        parts.tell(format!("member {name}"), value);
        Ok(())
    }

    fn enum_bases(&self, class: ClassId) -> String {
        let line = self.world.lineage(self.world.infos[large(class.0)].decl);
        let mut bases = line.iter().map(|at| &self.world.class_decls[*at]).filter(|one| !one.in_program());
        let base = bases.next().map_or("Enum", |one| &*one.decl.name);
        let own = self.world.own_type(class);
        match self.world.stands_for(&own).filter(|_| self.world.passes_for(&own).is_none()) {
            Some(mixed) => format!("{mixed} {base}"),
            None => base.to_owned(),
        }
    }
}
