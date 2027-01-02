use types::syntax::diagnostics::large;
use types::syntax::{ExprId, ExprKind, Passing};
use types::{ClassId, Type};

use crate::func::signatures::literal_type;
use crate::name::names::classes;
use crate::world::World;

fn unique(kinds: &[Type]) -> Vec<Type> {
    let mut found: Vec<Type> = Vec::new();
    for kind in kinds.iter().flat_map(Type::members) {
        if !found.contains(kind) {
            found.push(kind.clone());
        }
    }
    found
}

pub(crate) fn packed(passing: Passing, kind: String) -> String {
    match passing {
        Passing::Rest => format!("tuple[{kind}, ...]"),
        Passing::Named => format!("dict[str, {kind}]"),
        _ => kind,
    }
}

impl World<'_> {
    pub(crate) fn joined_text(&self, kinds: &[Type], is_filled: bool) -> Option<String> {
        let mut all = unique(kinds);
        let none = if all.contains(&Type::None) { " | None" } else { "" };
        all.retain(|kind| *kind != Type::None);
        let text = self.joined_tuples(&all, is_filled);
        let text = text.or_else(|| self.joined_classes(&all).filter(|_| is_filled));
        let names = || {
            let mut names: Vec<String> = Vec::new();
            for name in all.iter().map(ToString::to_string) {
                if !names.contains(&name) {
                    names.push(name);
                }
            }
            names.join(" | ")
        };
        (!all.is_empty()).then(|| self.as_written(&format!("{}{none}", text.unwrap_or_else(names))))
    }

    fn joined_tuples(&self, all: &[Type], is_filled: bool) -> Option<String> {
        let parts = |kind: &Type| match kind {
            Type::Tuple(parts) => Some(parts.to_vec()),
            _ => None,
        };
        let rows: Vec<Vec<Type>> = all.iter().map(parts).collect::<Option<_>>()?;
        let (first, rest) = rows.split_first()?;
        if rest.iter().any(|row| row.len() != first.len()) {
            let kind = self.joined_text(&rows.concat(), is_filled)?;
            return Some(packed(Passing::Rest, kind));
        }
        let column = |at: usize| {
            let kinds: Vec<Type> = rows.iter().map(|row| row[at].clone()).collect();
            self.joined_text(&kinds, is_filled).or_else(|| Some(Type::None.to_string()))
        };
        let columns: Vec<String> = (0..first.len()).map(column).collect::<Option<_>>()?;
        (!columns.is_empty()).then(|| format!("tuple[{}]", columns.join(", ")))
    }

    fn joined_classes(&self, all: &[Type]) -> Option<String> {
        let infos = all.iter().map(|kind| Some(&self.infos[large(kind.class()?.0)]));
        let infos = infos.collect::<Option<Vec<_>>>()?;
        let first = infos.first()?;
        let is_function = self.library_class(classes::CALLABLE) == Some(first.decl);
        if is_function || first.args.is_empty() || infos.iter().any(|info| info.decl != first.decl) {
            return None;
        }
        let column = |at: usize| {
            let kinds: Vec<Type> = infos.iter().map(|info| info.args[at].clone()).collect();
            self.joined_text(&kinds, true)
        };
        let columns: Vec<String> = (0..first.args.len()).map(column).collect::<Option<_>>()?;
        Some(format!("{}[{}]", self.class_decls[first.decl].decl.name, columns.join(", ")))
    }

    pub fn holds_nothing(&self, of: &Type) -> bool {
        let is_empty = |class: ClassId| {
            let args = &self.infos[large(class.0)].args;
            args.iter().any(|arg| *arg == Type::None || self.holds_nothing(arg))
        };
        of.class().is_some_and(is_empty)
    }

    pub(crate) fn default_kinds(&self, unit: usize, default: ExprId) -> Option<Vec<Type>> {
        let (exprs, found) = (&self.units[unit].module.exprs, &self.units[unit].found);
        let value = exprs[default].name().and_then(|name| found.value(name));
        let default = value.map_or(default, |at| found.values[at].written);
        let ExprKind::Tuple(all) = &exprs[default].kind else {
            return None;
        };
        let literal = |id: &ExprId| match &exprs[*id].kind {
            ExprKind::Literal(value) => literal_type(value),
            _ => Type::Unknown,
        };
        Some(all.iter().map(literal).collect())
    }
}
