use std::fs;
use std::hash::{DefaultHasher, Hash, Hasher};
use std::io;
use std::path::{Path, PathBuf};
use std::time::SystemTime;

const MOST: u64 = 256 << 20;
const FILES: usize = 8192;

pub struct Store {
    folder: PathBuf,
}

pub fn key(parts: &[&str]) -> String {
    let half = |salt: u8| {
        let mut hasher = DefaultHasher::new();
        salt.hash(&mut hasher);
        parts.hash(&mut hasher);
        hasher.finish()
    };
    format!("{:016x}{:016x}", half(0), half(1))
}

impl Store {
    pub fn open(folder: &Path) -> io::Result<Self> {
        fs::create_dir_all(folder)?;
        let store = Self { folder: folder.to_owned() };
        store.trim()?;
        Ok(store)
    }

    pub fn place(&self, key: &str) -> PathBuf {
        self.folder.join(key)
    }

    pub fn find(&self, key: &str) -> Option<PathBuf> {
        let path = self.folder.join(key);
        let file = fs::File::options().append(true).open(&path).ok()?;
        file.set_modified(SystemTime::now()).ok()?;
        Some(path)
    }

    pub fn unfinished(&self, key: &str) -> PathBuf {
        let worker = std::thread::current().id();
        self.folder.join(format!("{key}.{}.{worker:?}", std::process::id()))
    }

    pub fn keep(&self, key: &str) -> io::Result<PathBuf> {
        let path = self.folder.join(key);
        fs::rename(self.unfinished(key), &path)?;
        Ok(path)
    }

    pub fn told(&self, key: &str) -> Option<String> {
        fs::read_to_string(self.find(key)?).ok()
    }

    pub fn tell(&self, key: &str, text: &str) -> io::Result<()> {
        fs::write(self.unfinished(key), text)?;
        self.keep(key).map(|_| ())
    }

    fn trim(&self) -> io::Result<()> {
        let mut files = Vec::new();
        for entry in fs::read_dir(&self.folder)? {
            let entry = entry?;
            if let Ok(about) = entry.metadata() {
                files.push((about.modified()?, about.len(), entry.path()));
            }
        }
        files.sort();
        let mut size: u64 = files.iter().map(|(_, size, _)| size).sum();
        let mut count = files.len();
        for (_, long, path) in files {
            if size <= MOST && count <= FILES {
                break;
            }
            size -= long;
            count -= 1;
            let _ = fs::remove_file(path);
        }
        Ok(())
    }
}
