use std::fmt::Write;

use mir::types::syntax::Name;
use mir::types::{ClassId, Type};

use crate::emit::Out;
use crate::kinds::PAIR;
use crate::tables::Cell;

#[derive(Debug, Clone, Copy, PartialEq, Eq, PartialOrd, Ord)]
pub(crate) enum Glue {
    Drop,
    Deep,
    Copy,
}

const DEEP: &str = "%at = getelementptr i64, ptr @tt_state, i64 3
  %depth = load i64, ptr %at
  %is_far = icmp uge i64 %depth, 200
  br i1 %is_far, label %far, label %near, !prof !0
far:
  {far}
  ret void
near:
  %deeper = add i64 %depth, 1
  store i64 %deeper, ptr %at
  call void {deep}(ptr %from)
  %kept_at = getelementptr i64, ptr @tt_state, i64 4
  %kept = load ptr, ptr %kept_at
  %has_kept = icmp ne ptr %kept, null
  br i1 %has_kept, label %more, label %done, !prof !0
more:
  call void @tt_drop_kept(ptr @tt_state)
  br label %done
done:
  store i64 %depth, ptr %at";

struct Parts {
    code: String,
    made: usize,
}

impl Parts {
    fn line(&mut self, text: &str) -> String {
        let name = format!("%g{}", self.made);
        self.made += 1;
        let _ = writeln!(self.code, "  {name} = {text}");
        name
    }

    fn add(&mut self, text: &str) {
        let _ = writeln!(self.code, "  {text}");
    }
}

fn opened_box(slot: usize, parts: &mut Parts) -> (String, String, String) {
    let info = parts.line("load ptr, ptr %from");
    let at = parts.line(&format!("getelementptr {PAIR}, ptr %from, i32 0, i32 1"));
    let data = parts.line(&format!("load ptr, ptr {at}"));
    let slot = parts.line(&format!("getelementptr ptr, ptr {info}, i64 {slot}"));
    let found = parts.line(&format!("load ptr, ptr {slot}"));
    (info, data, found)
}

impl Out<'_> {
    pub(crate) fn glue(&mut self, how: Glue, of: &Type) -> String {
        let at = self.glued.entry((how, of.clone())).or_insert_with(|| {
            self.waiting.push((how, of.clone()));
            self.marks.mark(&format!("{how:?} {of}"))
        });
        format!(
            "@{}.{at}",
            match how {
                Glue::Drop => "drop",
                Glue::Deep => "deep",
                Glue::Copy => "twin",
            }
        )
    }

    pub(crate) fn glues(&mut self) -> String {
        let mut whole = String::new();
        while let Some((how, of)) = self.waiting.pop() {
            let name = self.glue(how, &of);
            let mut parts = Parts { code: String::new(), made: 0 };
            let params = if how == Glue::Copy { "ptr %to, ptr %from" } else { "ptr %from" };
            let placed = if how == Glue::Drop && self.holds_itself(&of) { " noinline" } else { "" };
            match how {
                Glue::Copy => self.copied(&of, &mut parts),
                Glue::Drop if matches!(of, Type::Class(..)) && self.kinds.classes.is_deep(&of) => {
                    self.let_go(&of, &mut parts);
                    let (deep, size) = (self.glue(Glue::Deep, &of), self.kinds.bytes(&of));
                    let far = format!("call void @tt_drop(ptr @tt_state, ptr {deep}, ptr %from, i64 {size})");
                    parts.add(&DEEP.replace("{deep}", &deep).replace("{far}", &far));
                }
                _ => self.dropped(&of, &mut parts),
            }
            let code = parts.code;
            let _ = writeln!(whole, "define internal void {name}({params}){placed} {{\n{code}  ret void\n}}");
        }
        whole
    }

    fn holds_itself(&self, of: &Type) -> bool {
        let Type::Class(id, _) = of else {
            return false;
        };
        self.kinds.classes[*id].fields.iter().any(|field| field.kind.members().contains(of))
    }

    fn part(&mut self, how: Glue, of: &Type, (to, from): (&str, &str), parts: &mut Parts) {
        let needs = self.kinds.classes.needs_drop(of);
        let held = self.kinds.held(of);
        match how {
            Glue::Drop | Glue::Deep if needs => {
                let glue = self.glue(how, of);
                parts.add(&format!("call void {glue}(ptr {from})"));
            }
            Glue::Drop | Glue::Deep => {}
            Glue::Copy if needs => {
                let glue = self.glue(how, of);
                parts.add(&format!("call void {glue}(ptr {to}, ptr {from})"));
            }
            Glue::Copy => {
                let bits = parts.line(&format!("load {held}, ptr {from}"));
                parts.add(&format!("store {held} {bits}, ptr {to}"));
            }
        }
    }

    fn fields(&mut self, how: Glue, of: &Type, kinds: &[Type], parts: &mut Parts) {
        let held = self.kinds.held(of);
        for (at, kind) in kinds.iter().enumerate() {
            if how == Glue::Drop && !self.kinds.classes.needs_drop(kind) {
                continue;
            }
            let from = parts.line(&format!("getelementptr {held}, ptr %from, i32 0, i32 {at}"));
            let to = if how == Glue::Copy {
                parts.line(&format!("getelementptr {held}, ptr %to, i32 0, i32 {at}"))
            } else {
                String::new()
            };
            self.part(how, kind, (&to, &from), parts);
        }
    }

    fn dropped(&mut self, of: &Type, parts: &mut Parts) {
        match of {
            Type::Str => {
                let block = parts.line("load ptr, ptr %from");
                parts.add(&format!("call void @drop_text(ptr {block})"));
            }
            Type::Class(id, _) if self.kinds.classes[*id].is_open => {
                let (_, data, drops) = opened_box(DROPS, parts);
                if !self.kinds.classes.is_deep(of) {
                    self.let_go(of, parts);
                }
                parts.add(&format!("call void {drops}(ptr {data})"));
                parts.add(&format!("call void @give(ptr {data})"));
            }
            Type::Class(id, _) | Type::Bare(id, _) => {
                let class = &self.kinds.classes[*id];
                if let Some(ends) = class.ends {
                    parts.line(&format!("call i1 {}(ptr %from)", self.symbol(ends)));
                }
                let kinds: Vec<Type> = class.fields.iter().map(|field| field.kind.clone()).collect();
                self.fields(Glue::Drop, of, &kinds, parts);
            }
            Type::Tuple(all) => self.fields(Glue::Drop, of, all, parts),
            Type::Union(all) => self.members(Glue::Drop, of, all, parts),
            _ => {}
        }
    }

    fn let_go(&self, of: &Type, parts: &mut Parts) {
        let Type::Class(id, _) = of else {
            return;
        };
        let Some(at) = self.kinds.classes[*id].counts else {
            return;
        };
        let place = parts.line(&format!("getelementptr {PAIR}, ptr %from, i32 0, i32 1"));
        let data = parts.line(&format!("load ptr, ptr {place}"));
        let (holders, count) = self.holders((*id, at), &data, parts);
        let is_last = parts.line(&format!("icmp eq i64 {count}, 0"));
        parts.add(&format!("br i1 {is_last}, label %last, label %held\nheld:"));
        let fewer = parts.line(&format!("sub i64 {count}, 1"));
        parts.add(&format!("store i64 {fewer}, ptr {holders}\n  ret void\nlast:"));
    }

    fn holders(&self, (id, at): (ClassId, usize), data: &str, parts: &mut Parts) -> (String, String) {
        let held = self.kinds.held(&Type::Bare(id, self.kinds.classes[id].name.clone()));
        let holders = parts.line(&format!("getelementptr {held}, ptr {data}, i32 0, i32 {at}"));
        let count = parts.line(&format!("load i64, ptr {holders}"));
        (holders, count)
    }

    fn copied(&mut self, of: &Type, parts: &mut Parts) {
        match of {
            Type::Str => {
                let bits = parts.line("load { ptr, i64 }, ptr %from");
                let block = parts.line(&format!("extractvalue {{ ptr, i64 }} {bits}, 0"));
                parts.add(&format!("call void @keep_text(ptr {block})"));
                parts.add(&format!("store {{ ptr, i64 }} {bits}, ptr %to"));
            }
            Type::Class(id, _) if self.kinds.classes[*id].is_open => {
                let Some(at) = self.kinds.classes[*id].counts else {
                    return self.copied_box(parts);
                };
                let (info, data, _) = opened_box(COPIES, parts);
                let (holders, count) = self.holders((*id, at), &data, parts);
                let more = parts.line(&format!("add i64 {count}, 1"));
                parts.add(&format!("store i64 {more}, ptr {holders}"));
                parts.add(&format!("store ptr {info}, ptr %to"));
                let into = parts.line(&format!("getelementptr {PAIR}, ptr %to, i32 0, i32 1"));
                parts.add(&format!("store ptr {data}, ptr {into}"));
            }
            Type::Class(id, _) | Type::Bare(id, _) => {
                let class = &self.kinds.classes[*id];
                if let Some(copies) = class.copies {
                    parts.line(&format!("call i1 {}(ptr %to, ptr %from)", self.symbol(copies)));
                    return;
                }
                let kinds: Vec<Type> = class.fields.iter().map(|field| field.kind.clone()).collect();
                self.fields(Glue::Copy, of, &kinds, parts);
            }
            Type::Tuple(all) => self.fields(Glue::Copy, of, all, parts),
            Type::Union(all) => self.members(Glue::Copy, of, all, parts),
            _ => self.part(Glue::Copy, of, ("%to", "%from"), parts),
        }
    }

    fn copied_box(&mut self, parts: &mut Parts) {
        let (info, data, copies) = opened_box(COPIES, parts);
        let wide = parts.line(&format!("getelementptr i64, ptr {info}, i64 {SIZE}"));
        let size = parts.line(&format!("load i64, ptr {wide}"));
        let room = parts.line(&format!("call ptr @take(i64 {size})"));
        parts.add(&format!("call void {copies}(ptr {room}, ptr {data})"));
        parts.add(&format!("store ptr {info}, ptr %to"));
        let into = parts.line(&format!("getelementptr {PAIR}, ptr %to, i32 0, i32 1"));
        parts.add(&format!("store ptr {room}, ptr {into}"));
    }

    fn members(&mut self, how: Glue, of: &Type, all: &[Type], parts: &mut Parts) {
        let held = self.kinds.held(of);
        let tag = parts.line("load i64, ptr %from");
        let payload = parts.line(&format!("getelementptr {held}, ptr %from, i32 0, i32 1"));
        let mut into = String::new();
        if how == Glue::Copy {
            parts.add(&format!("store i64 {tag}, ptr %to"));
            into = parts.line(&format!("getelementptr {held}, ptr %to, i32 0, i32 1"));
        }
        let numbers: Vec<u64> = all.iter().map(|one| self.kinds.number(one)).collect();
        let arms: Vec<String> = numbers.iter().map(|n| format!("i64 {n}, label %m{n}")).collect();
        parts.add(&format!("switch i64 {tag}, label %rest [ {} ]", arms.join(" ")));
        for (one, number) in all.iter().zip(numbers) {
            let _ = writeln!(parts.code, "m{number}:");
            if self.kinds.classes.is_boxed(one) {
                self.boxed(how, one, (&into, &payload), parts);
            } else {
                self.part(how, one, (&into, &payload), parts);
            }
            parts.add("br label %rest");
        }
        parts.code.push_str("rest:\n");
    }

    fn boxed(&mut self, how: Glue, one: &Type, (into, payload): (&str, &str), parts: &mut Parts) {
        let from = parts.line(&format!("load ptr, ptr {payload}"));
        if how == Glue::Drop {
            self.part(how, one, ("", &from), parts);
            return parts.add(&format!("call void @give(ptr {from})"));
        }
        let bytes = self.kinds.bytes(one);
        let room = parts.line(&format!("call ptr @take(i64 {bytes})"));
        self.part(how, one, (&room, &from), parts);
        parts.add(&format!("store ptr {room}, ptr {into}"));
    }

    fn cell(&self, id: ClassId, of: &Type, cell: Option<Cell>) -> String {
        let classes = self.kinds.classes;
        match cell {
            None => "ptr null".to_owned(),
            Some(Cell::Method(method)) => format!("ptr {}", self.symbol(method)),
            Some(Cell::Field(number)) => {
                let (held, fields) = (self.kinds.held(of), classes.protocol_fields());
                let named = |name: &Name| classes[id].fields.iter().position(|field| field.name == *name);
                let wanted = fields.get(number).map(|(protocol, at)| &classes[*protocol].fields[*at].name);
                let at = wanted.and_then(named).unwrap_or(0);
                format!("i64 ptrtoint (ptr getelementptr ({held}, ptr null, i32 0, i32 {at}) to i64)")
            }
        }
    }

    pub(crate) fn infos(&mut self) -> String {
        let mut out = String::new();
        let classes = self.kinds.classes;
        for (at, class) in classes.0.iter().enumerate() {
            if !class.is_open && class.base.is_none() && class.fits.is_empty() && class.mixes.is_empty() {
                continue;
            }
            let id = ClassId(mir::types::syntax::diagnostics::small(at));
            let bare = Type::Bare(id, class.name.clone());
            let of = if class.is_open { bare } else { Type::Class(id, class.name.clone()) };
            let base = class.base.map_or("null".to_owned(), |base| self.kinds.info(base));
            let shows = class.shows.map_or("null".to_owned(), |shows| self.symbol(shows));
            let (drops, copies) = (self.glue(Glue::Drop, &of), self.glue(Glue::Copy, &of));
            let whole = class.home.as_ref().filter(|home| &***home != "__main__");
            let whole = whole.map_or_else(|| class.name.to_string(), |home| format!("{home}.{}", class.name));
            let name = self.texts.name(&whole);
            let mut slots: Vec<String> = vec![format!("ptr {base}"), format!("ptr {name}")];
            slots.push(format!("i64 {}", whole.len()));
            slots.push(format!("i64 {}", self.kinds.bytes(&of)));
            slots.extend([shows, drops, copies].map(|one| format!("ptr {one}")));
            slots.extend(self.kinds.tables.row(id).iter().map(|cell| self.cell(id, &of, *cell)));
            let kinds: Vec<&str> = slots.iter().map(|s| s.split(' ').next().unwrap_or("")).collect();
            let _ = writeln!(
                out,
                "{} = internal constant {{ {} }} {{ {} }}",
                self.kinds.info(id),
                kinds.join(", "),
                slots.join(", ")
            );
        }
        out
    }
}

pub(crate) const SIZE: usize = 3;
const DROPS: usize = 5;
pub(crate) const COPIES: usize = 6;
pub(crate) const SLOTS: usize = 7;
