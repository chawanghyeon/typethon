use resolve::Bound;

use crate::world::{PROGRAM, World};

impl World<'_> {
    pub fn as_written(&self, shown: &str) -> String {
        let (mut out, mut word, mut quote) = (String::new(), String::new(), None);
        for letter in shown.chars().chain(std::iter::once('\0')) {
            if quote.is_none() && (letter.is_alphanumeric() || letter == '_' || letter == '.') {
                word.push(letter);
                continue;
            }
            out.push_str(&self.name_written(&std::mem::take(&mut word)));
            quote = match quote {
                Some(open) if open == letter => None,
                None if matches!(letter, '"' | '\'') => Some(letter),
                other => other,
            };
            out.push(letter);
        }
        out.pop();
        out
    }

    fn name_written(&self, name: &str) -> String {
        let found = &self.units[PROGRAM].found;
        if name.is_empty() || name.contains('.') || found.bound(name).is_some() || self.is_builtin_class(name)
        {
            return name.to_owned();
        }
        let holder = found.names().find(|alias| match found.bound(alias) {
            Some(Bound::Module(module)) => self
                .modules
                .get(module)
                .and_then(|home| self.member(*home, name))
                .is_some_and(|(_, bound)| matches!(bound, Bound::Class(_))),
            _ => false,
        });
        holder.map_or_else(|| name.to_owned(), |alias| format!("{alias}.{name}"))
    }

    fn is_builtin_class(&self, name: &str) -> bool {
        matches!(self.bound(PROGRAM, name), Some((_, Bound::Class(_))))
    }
}
