use std::collections::BTreeSet;
use types::syntax::diagnostics::{Edit, Fix, large};
use types::{ClassId, Type};

use crate::world::World;

const LONGEST: usize = 100;

const SAID: &str = "add `@dataclass` for a repr";

fn fields_shown(name: &str, fields: &[String]) -> Vec<String> {
    let parts: Vec<String> = fields.iter().map(|field| format!("{field}={{self.{field}!r}}")).collect();
    let whole = format!("return f\"{name}({})\"", parts.join(", "));
    let Some((last, before)) = parts.split_last().filter(|_| whole.len() > LONGEST) else {
        return vec![whole];
    };
    let first = if before.is_empty() { format!("{name}(") } else { String::new() };
    let mut out = vec!["return (".to_owned()];
    for (at, part) in before.iter().enumerate() {
        let start = if at == 0 { format!("{name}(") } else { String::new() };
        out.push(format!("    f\"{start}{part}, \""));
    }
    out.push(format!("    f\"{first}{last})\""));
    out.push(")".to_owned());
    out
}

impl World<'_> {
    fn runs(&self, of: &Type, seen: &mut BTreeSet<ClassId>) -> bool {
        match of {
            Type::Func(_) | Type::Raw(_) => true,
            Type::Tuple(all) | Type::Union(all) => all.iter().any(|one| self.runs(one, seen)),
            _ => of.class().is_some_and(|class| {
                let args = &self.infos[large(class.0)].args;
                seen.insert(class) && args.iter().any(|one| self.runs(one, seen))
            }),
        }
    }

    pub fn unshown(&self, of: &Type, is_text: bool, seen: &mut BTreeSet<ClassId>) -> Option<Type> {
        match of {
            Type::Func(_) | Type::Raw(_) => Some(of.clone()),
            Type::Tuple(all) => all.iter().find_map(|one| self.unshown(one, false, seen)),
            Type::Union(all) => all.iter().find_map(|one| self.unshown(one, is_text, seen)),
            _ => of.class().and_then(|class| self.unshown_class(class, is_text, seen)),
        }
    }

    pub(crate) fn unshown_class(
        &self,
        class: ClassId,
        is_text: bool,
        seen: &mut BTreeSet<ClassId>,
    ) -> Option<Type> {
        let info = &self.infos[large(class.0)];
        let has = |name: &str| self.find_method(class, name).is_some();
        if !seen.insert(class) || self.classes[class].is_protocol {
            return None;
        }
        if !self.class_decls[info.decl].in_program() {
            return info.args.iter().find_map(|one| self.unshown(one, false, seen));
        }
        if (is_text && has("__str__")) || has("__repr__") || has("__show__") {
            return None;
        }
        if !self.is_shown(class) {
            return Some(self.own_type(class));
        }
        let fields = self.classes[class].fields.iter().enumerate();
        let mut kept = fields.filter(|(at, _)| info.rules.get(*at).is_none_or(|rule| rule.shows));
        kept.find_map(|(_, field)| self.unshown(&field.kind, false, seen))
    }

    pub fn written_repr(&self, class: ClassId) -> Fix {
        let info = &self.infos[large(class.0)];
        let home = &self.class_decls[info.decl];
        let sources = self.input.sources;
        let Some((first, last)) = home.decl.body.first().zip(home.decl.body.last()) else {
            return Fix::help(SAID);
        };
        let Some(indent) = sources.indent(first.span).filter(|_| home.in_program()) else {
            return Fix::help(SAID);
        };
        let fields = self.classes[class].fields.iter();
        let shown: Vec<String> = fields
            .filter(|field| !self.runs(&field.kind, &mut BTreeSet::new()))
            .map(|field| field.name.to_string())
            .filter(|name| !name.contains('$'))
            .collect();
        let lines = fields_shown(&home.decl.name, &shown);
        let body: String = lines.iter().map(|line| format!("\n{indent}{}{line}", inside(indent))).collect();
        let text = format!("\n\n{indent}def __repr__(self) -> str:{body}");
        let edit = Edit { span: sources.line_end(last.span), text };
        Fix::unsafe_one(format!("{SAID}, or a `__repr__` that shows its fields"), vec![edit])
    }
}

fn inside(indent: &str) -> &str {
    if indent.is_empty() { "    " } else { &indent[..indent.len().min(4)] }
}
