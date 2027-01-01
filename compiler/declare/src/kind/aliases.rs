use types::Type;
use types::syntax::diagnostics::{Code, Fix};
use types::syntax::{self as ast, Binary, ExprKind as Ast, Name};

use crate::func::funcs::Scope;
use crate::kind::kinds;
use crate::world::World;
use crate::{Checked, Failed};

impl World<'_> {
    pub fn alias(&mut self, unit: usize, name: &Name, id: ast::ExprId) -> Checked<Type> {
        if self.naming.contains(&(unit, id)) {
            self.recursive.insert((unit, id));
            return Err(Failed);
        }
        self.naming.push((unit, id));
        let made = kinds::annotated(self, &Scope { unit, ..Scope::default() }, id);
        self.naming.pop();
        if !self.recursive.contains(&(unit, id)) {
            return made;
        }
        let missing = self.json_missing(unit, name, id);
        if missing.as_ref().is_some_and(Vec::is_empty) {
            return self.any_type();
        }
        if self.told_alias.insert((unit, id)) {
            self.told_itself(name, (unit, id), missing);
        }
        Err(Failed)
    }

    fn told_itself(&mut self, name: &Name, (unit, id): (usize, ast::ExprId), missing: Option<Vec<String>>) {
        let written = self.text(unit, id);
        let (text, help) = match missing {
            Some(missing) => (
                format!(
                    "`{name}` holds some kinds of a JSON value, and typethon reads such a type as `Any`, which holds all"
                ),
                format!("add `| {}`", missing.join(" | ")),
            ),
            None => (
                format!(
                    "`{name}` names itself, and a type alias is another name for a type that is already complete"
                ),
                format!(
                    "write a `@dataclass` class `{name}` with a field that holds it, `items: {}`",
                    written.replace('"', "'")
                ),
            ),
        };
        let span = self.units[unit].module.exprs[id].span;
        self.error_with(Code::InvalidTypeForm, span, text, Fix::help(help));
    }

    fn json_missing(&self, unit: usize, name: &Name, id: ast::ExprId) -> Option<Vec<String>> {
        let mut found = Vec::new();
        self.json_parts((unit, name), id, &mut found)?;
        let is_json = ["str", "float", "bool"].iter().any(|kind| found.iter().any(|one| one == kind));
        let all = [
            format!("dict[str, \"{name}\"]"),
            format!("list[\"{name}\"]"),
            "str".into(),
            "float".into(),
            "bool".into(),
            "None".into(),
        ];
        is_json.then(|| all.into_iter().filter(|one| !found.contains(one)).collect())
    }

    fn json_parts(&self, at: (usize, &Name), id: ast::ExprId, found: &mut Vec<String>) -> Option<()> {
        match &self.units[at.0].module.exprs[id].kind {
            Ast::Binary(Binary::BitOr, left, right) => {
                self.json_parts(at, *left, found)?;
                self.json_parts(at, *right, found)
            }
            Ast::Subscript(of, inside) if self.text(at.0, *of) == "Union" => {
                let all = kinds::inner(self, at.0, *inside);
                all.into_iter().try_for_each(|one| self.json_parts(at, one, found))
            }
            _ => {
                found.push(self.json_part(at, id)?);
                Some(())
            }
        }
    }

    fn json_part(&self, (unit, name): (usize, &Name), id: ast::ExprId) -> Option<String> {
        let written = self.text(unit, id);
        let plain: String =
            written.chars().filter(|c| !c.is_whitespace() && !matches!(c, '"' | '\'')).collect();
        let keyed = plain.strip_prefix("dict[str,").and_then(|rest| rest.strip_suffix(']'));
        let listed = plain.strip_prefix("list[").and_then(|rest| rest.strip_suffix(']'));
        match (keyed, listed) {
            (Some(item), _) if item == &**name => Some(format!("dict[str, \"{name}\"]")),
            (_, Some(item)) if item == &**name => Some(format!("list[\"{name}\"]")),
            _ => ["str", "int", "float", "bool", "None"].contains(&written).then(|| written.to_owned()),
        }
    }
}
