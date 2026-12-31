use types::syntax::diagnostics::{large, small};
use types::syntax::{self as ast, Literal, Name, StmtKind as Ast};
use types::{ClassId, ExprId, ExprKind, Type};

use crate::context::FnCx;
use crate::{Checked, Failed};

impl FnCx<'_, '_> {
    pub(crate) fn class_constant(&mut self, class: ClassId, name: &Name) -> Option<ExprId> {
        self.constant_of(self.world.infos[large(class.0)].decl, name)
    }

    fn constant_home(&self, class: usize, name: &Name) -> Option<(usize, ast::ExprId)> {
        self.world.lineage(class).into_iter().find_map(|at| {
            let decl = &self.world.class_decls[at];
            let exprs = &self.world.units[decl.unit].module.exprs;
            let is_it =
                |target: &ast::ExprId| matches!(&exprs[*target].kind, ast::ExprKind::Name(n) if n == name);
            let mut values = decl.decl.body.iter().filter_map(|stmt| match &stmt.kind {
                Ast::Assign(targets, value) if targets.iter().any(is_it) => Some(*value),
                Ast::Annotated { target, value: Some(value), .. } if is_it(target) => Some(*value),
                _ => None,
            });
            values.next().map(|value| (at, value))
        })
    }

    fn homes_below(&self, class: ClassId, name: &Name) -> Vec<ClassId> {
        let home = |id: ClassId| self.constant_home(self.world.infos[large(id.0)].decl, name);
        let mut found: Vec<ClassId> = Vec::new();
        for id in (0..self.world.infos.len()).map(|at| ClassId(small(at))) {
            let above = self.world.classes[id].base;
            let is_new = id != class && above.is_some_and(|above| home(above) != home(id));
            if is_new && self.world.classes.is_below(id, class) {
                let place = found.iter().position(|one| self.world.classes.is_below(*one, id));
                found.insert(place.unwrap_or(found.len()), id);
            }
        }
        found
    }

    pub(crate) fn constant_read(
        &mut self,
        of: ExprId,
        class: ClassId,
        name: &Name,
    ) -> Checked<Option<ExprId>> {
        let Some(mut whole) = self.class_constant(class, name) else {
            return Ok(None);
        };
        let below = if self.exact_class(of).is_some() { Vec::new() } else { self.homes_below(class, name) };
        if below.is_empty() {
            return Ok(Some(whole));
        }
        let span = self.tree[of].span;
        let (local, read) = self.lent(of);
        for one in below {
            let made = self.class_constant(one, name).ok_or(Failed)?;
            let joined = self.one_type(&self.of(made), &self.of(whole), span)?;
            let then = self.fitted(made, &joined).ok_or(Failed)?;
            let other = self.fitted(whole, &joined).ok_or(Failed)?;
            let test = self.add(ExprKind::IsClass(read, one), Type::Bool, span);
            whole = self.add(ExprKind::Choice(test, then, other), joined, span);
        }
        let kind = self.of(whole);
        Ok(Some(self.add(ExprKind::Set(local, of, whole), kind, span)))
    }

    pub(crate) fn constant_of(&mut self, class: usize, name: &Name) -> Option<ExprId> {
        let (at, value) = self.constant_home(class, name)?;
        if self.constants.iter().any(|(_, known)| known == name) {
            return None;
        }
        self.constants.push((at, name.clone()));
        let unit = self.world.class_decls[at].unit;
        let outer = (self.scope.unit, self.exprs);
        let names = std::mem::take(&mut self.names);
        let stored = std::mem::take(&mut self.stored);
        (self.scope.unit, self.exprs) = (unit, &self.world.units[unit].module.exprs);
        let made = self.expr(value).ok();
        (self.scope.unit, self.exprs) = outer;
        (self.names, self.stored) = (names, stored);
        self.constants.pop();
        made
    }

    pub(crate) fn constant_beside(&mut self, name: &Name) -> Option<ExprId> {
        let (class, _) = self.constants.last().cloned()?;
        self.constant_of(class, name)
    }

    pub(crate) fn is_endless(&self, test: ast::ExprId) -> bool {
        match &self.exprs[test].kind {
            ast::ExprKind::Literal(value) => match value {
                Literal::Bool(yes) => *yes,
                Literal::Int(number) => *number != 0,
                Literal::Float(number) => *number != 0.0,
                Literal::Str(text) => !text.is_empty(),
                _ => false,
            },
            _ => false,
        }
    }

    pub(crate) fn match_names(&mut self, class: ClassId) -> Option<Vec<Name>> {
        let written = self.class_constant(class, &Name::from("__match_args__"));
        if let Some(made) = written {
            let ExprKind::Make(parts) = &self.tree[made].kind else { return None };
            let part = |part: &ExprId| match &self.tree[*part].kind {
                ExprKind::Literal(Literal::Str(name)) => Some(Name::from(&**name)),
                _ => None,
            };
            return parts.iter().map(part).collect();
        }
        let info = &self.world.infos[large(class.0)];
        if self.scope.unit == 0 {
            info.data?;
        }
        let fields = self.world.classes[class].fields.iter().zip(&info.rules);
        Some(fields.filter(|(_, rule)| !rule.by_name).map(|(field, _)| field.name.clone()).collect())
    }
}
