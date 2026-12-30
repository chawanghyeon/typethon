#if defined(__SANITIZE_ADDRESS__)
#define TT_HEAP 0
#elif defined(__has_feature)
#if __has_feature(address_sanitizer)
#define TT_HEAP 0
#endif
#endif
#ifndef TT_HEAP
#define TT_HEAP 1
#endif
#ifdef __APPLE__
#include <malloc/malloc.h>
#else
#include <malloc.h>
#endif

enum { TT_PAGE_BITS = 16, TT_STEP_BITS = 4, TT_SMALL = 1024, TT_BATCH = 4096 };
enum { TT_CLASSES = (TT_SMALL >> TT_STEP_BITS) + 1 };

#if TT_HEAP
#include <sys/mman.h>

#ifndef MAP_NORESERVE
#define MAP_NORESERVE 0
#endif

#define TT_PAGE_SIZE ((size_t)1 << TT_PAGE_BITS)
#define TT_HEAP_MOST ((size_t)1 << 36)
#define TT_HEAP_LEAST ((size_t)1 << 28)
#define TT_PAGES_KEPT 1024

typedef struct tt_page tt_page;
typedef void *__attribute__((may_alias)) tt_link;

struct tt_page {
    void *free;
    char *fresh, *end;
    tt_page *before, *after;
    uint32_t used, size;
    bool full, bare;
};

static tt_page *tt_page_now[TT_CLASSES];
static tt_page *tt_page_open[TT_CLASSES];
static tt_page *tt_page_empty;
static tt_page *tt_page_table;
static uintptr_t tt_heap_base;
static size_t tt_heap_span;
static size_t tt_heap_used;
static size_t tt_page_spare;

static bool tt_heap_reserve(void) {
    static bool tried;
    if (tried) return false;
    tried = true;
    for (size_t span = TT_HEAP_MOST; span >= TT_HEAP_LEAST; span >>= 1) {
        void *at = mmap(NULL, span, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANON | MAP_NORESERVE, -1, 0);
        if (at == MAP_FAILED) continue;
        tt_heap_base = (uintptr_t)at;
        tt_heap_span = span;
        tt_page_table = at;
        tt_heap_used = ((span >> TT_PAGE_BITS) * sizeof(tt_page) + TT_PAGE_SIZE - 1) >> TT_PAGE_BITS << TT_PAGE_BITS;
        return true;
    }
    return false;
}

static char *tt_page_start(const tt_page *page) {
    return (char *)tt_heap_base + ((size_t)(page - tt_page_table) << TT_PAGE_BITS);
}

static tt_page *tt_page_new(void) {
    tt_page *page = tt_page_empty;
    if (page) {
        tt_page_empty = page->after;
        if (!page->bare) tt_page_spare--;
        return page;
    }
    if (tt_heap_used + TT_PAGE_SIZE > tt_heap_span && !(tt_heap_span == 0 && tt_heap_reserve())) return NULL;
    page = &tt_page_table[tt_heap_used >> TT_PAGE_BITS];
    tt_heap_used += TT_PAGE_SIZE;
    return page;
}

static void tt_page_unlink(tt_page *page, size_t k) {
    if (page->before) page->before->after = page->after;
    else tt_page_open[k] = page->after;
    if (page->after) page->after->before = page->before;
}

static void tt_page_carve(tt_page *page) {
    size_t size = page->size, count = TT_BATCH / size, left = (size_t)(page->end - page->fresh) / size;
    char *at = page->fresh, *last = at + ((count < left ? count : left) - 1) * size;
    page->free = at;
    page->fresh = last + size;
    for (; at < last; at += size) *(tt_link *)(void *)at = at + size;
    *(tt_link *)(void *)last = NULL;
}

static tt_page *tt_page_next(size_t k) {
    tt_page *page = tt_page_open[k];
    if (page) {
        tt_page_unlink(page, k);
        page->full = false;
        return page;
    }
    page = tt_page_new();
    if (!page) return NULL;
    size_t size = k << TT_STEP_BITS;
    char *start = tt_page_start(page);
    *page = (tt_page){.fresh = start, .end = start + TT_PAGE_SIZE / size * size, .size = (uint32_t)size};
    return page;
}

__attribute__((noinline)) static void *tt_small_slow(size_t k) {
    tt_page *page = tt_page_now[k];
    if (page && page->fresh == page->end) {
        page->full = true;
        page = NULL;
    }
    if (!page) page = tt_page_next(k);
    tt_page_now[k] = page;
    if (!page) return NULL;
    if (!page->free) tt_page_carve(page);
    void *made = page->free;
    page->free = *(tt_link *)made;
    page->used++;
    return made;
}

static inline void *tt_small(size_t n) {
    size_t k = n ? (n + (1 << TT_STEP_BITS) - 1) >> TT_STEP_BITS : 1;
    tt_page *page = tt_page_now[k];
    if (!page || !page->free) return tt_small_slow(k);
    void *made = page->free;
    page->free = *(tt_link *)made;
    page->used++;
    return made;
}

static void tt_page_retire(tt_page *page) {
    page->bare = tt_page_spare >= TT_PAGES_KEPT;
    if (page->bare) madvise(tt_page_start(page), TT_PAGE_SIZE, MADV_DONTNEED);
    else tt_page_spare++;
    page->after = tt_page_empty;
    tt_page_empty = page;
}

__attribute__((noinline)) static void tt_page_freed(tt_page *page) {
    size_t k = page->size >> TT_STEP_BITS;
    if (page == tt_page_now[k]) return;
    if (page->used == 0) {
        if (!page->full) tt_page_unlink(page, k);
        tt_page_retire(page);
        return;
    }
    page->full = false;
    page->before = NULL;
    page->after = tt_page_open[k];
    if (page->after) page->after->before = page;
    tt_page_open[k] = page;
}

static inline tt_page *tt_page_of(const void *p) {
    size_t at = (uintptr_t)p - tt_heap_base;
    return at < tt_heap_span ? &tt_page_table[at >> TT_PAGE_BITS] : NULL;
}

static inline void tt_heap_give(void *p) {
    tt_page *page = tt_page_of(p);
    __asm__("" : "+r"(p));
    if (!page) {
        free(p);
        return;
    }
    *(tt_link *)p = page->free;
    page->free = p;
    if (--page->used == 0 || page->full) tt_page_freed(page);
    __asm__ volatile("" : : : "memory");
}

static inline void *tt_heap_take(size_t n) {
    void *p = n <= TT_SMALL ? tt_small(n) : NULL;
    return p ? p : malloc(n ? n : 1);
}

static size_t tt_heap_held(const void *p) { return tt_page_of(p) ? tt_page_of(p)->size : 0; }

static void *tt_heap_retake(void *old, size_t n) {
    size_t held = tt_heap_held(old);
    if (!held) return realloc(old, n ? n : 1);
    if (n <= held && n * 2 > held) return old;
    void *p = tt_heap_take(n);
    if (!p) return NULL;
    memcpy(p, old, n < held ? n : held);
    tt_heap_give(old);
    return p;
}
#else
static inline void tt_heap_give(void *p) { free(p); }

static inline void *tt_heap_take(size_t n) { return malloc(n ? n : 1); }

static size_t tt_heap_held(const void *p) {
    (void)p;
    return 0;
}

static void *tt_heap_retake(void *old, size_t n) { return realloc(old, n ? n : 1); }
#endif

static size_t tt_usable(void *p) {
    size_t held = tt_heap_held(p);
    if (held) return held;
#ifdef __APPLE__
    return malloc_size(p);
#else
    return malloc_usable_size(p);
#endif
}
