#include "config.h"

static int eq(const char *a, const char *b) {
    while (*a && *a == *b) { ++a; ++b; }
    return *a == *b;
}
static size_t length(const char *s) { size_t n = 0; while (s[n]) ++n; return n; }
static int copy(char *dst, size_t cap, const char *src) {
    size_t n = length(src);
    if (n >= cap) return 0;
    for (size_t i = 0; i <= n; ++i) dst[i] = src[i];
    return 1;
}
static void zero(void *ptr, size_t n) { unsigned char *p = ptr; while (n--) *p++ = 0; }
static int number(const char *s, unsigned min, unsigned max, unsigned *out) {
    unsigned n = 0;
    if (!*s) return 0;
    while (*s) {
        if (*s < '0' || *s > '9' || n > max / 10) return 0;
        n = n * 10 + (unsigned)(*s++ - '0');
        if (n > max) return 0;
    }
    if (n < min) return 0;
    *out = n; return 1;
}
static int color(const char *s, uint32_t *out) {
    if (length(s) != 7 || *s++ != '#') return 0;
    uint32_t n = 0;
    for (unsigned i = 0; i < 6; ++i) {
        unsigned c = (unsigned char)s[i], v;
        if (c >= '0' && c <= '9') v = c - '0';
        else if (c >= 'a' && c <= 'f') v = c - 'a' + 10;
        else if (c >= 'A' && c <= 'F') v = c - 'A' + 10;
        else return 0;
        n = n * 16 + v;
    }
    *out = n; return 1;
}
static int identifier(const char *s) {
    if (!*s || length(s) >= 32) return 0;
    for (; *s; ++s)
        if (!((*s >= 'a' && *s <= 'z') || (*s >= 'A' && *s <= 'Z') ||
              (*s >= '0' && *s <= '9') || *s == '_' || *s == '-')) return 0;
    return 1;
}
int bm_path_valid(const char *s) {
    if (*s != '/' && *s != '\\') return 0;
    const char *start = ++s;
    for (;;) {
        if (*s == '/' || *s == '\\' || !*s) {
            size_t n = (size_t)(s - start);
            if (!n || (n == 1 && start[0] == '.') ||
                (n == 2 && start[0] == '.' && start[1] == '.')) return 0;
            if (!*s) return 1;
            start = s + 1;
        } else if ((unsigned char)*s < 32 || (unsigned char)*s > 126 ||
                   *s == ':' || *s == '*' || *s == '?' || *s == '"' ||
                   *s == '<' || *s == '>' || *s == '|') return 0;
        ++s;
    }
}
void bm_config_defaults(BMConfig *c) {
    zero(c, sizeof(*c));
    copy(c->title, sizeof(c->title), "Where to next?");
    copy(c->theme, sizeof(c->theme), "/EFI/BootManager/theme.ini");
}
void bm_theme_defaults(BMTheme *t) {
    zero(t, sizeof(*t));
    t->background = 0x101521; t->surface = 0x1c2535;
    t->foreground = 0xf3f5fa; t->muted = 0x9baac0; t->accent = 0x89b4fa;
    t->wallpaper_dim = 45; t->corner_radius = 16; t->row_height = 82;
}
static char *trim(char *s) {
    while (*s == ' ' || *s == '\t' || *s == '\r') ++s;
    size_t n = length(s);
    while (n && (s[n-1] == ' ' || s[n-1] == '\t' || s[n-1] == '\r')) s[--n] = 0;
    return s;
}

static unsigned parse(const char *data, size_t size, BMConfig *c, BMTheme *t) {
    if (size > BM_MAX_CONFIG || !size) return 1;
    char line[1024];
    unsigned line_no = 0, section = 0, seen = 0, boot_seen = 0, theme_seen = 0;
    BMEntry *e = 0;
    for (size_t pos = 0; pos < size;) {
        ++line_no;
        size_t n = 0;
        while (pos < size && data[pos] != '\n') {
            unsigned char ch = (unsigned char)data[pos++];
            if (n >= sizeof(line)-1 || (ch < 32 && ch != '\t' && ch != '\r') || ch > 126)
                return line_no;
            line[n++] = (char)ch;
        }
        if (pos < size) ++pos;
        line[n] = 0;
        char *s = trim(line);
        if (!*s || *s == '#' || *s == ';') continue;
        if (*s == '[') {
            n = length(s);
            if (n < 3 || s[n-1] != ']') return line_no;
            s[n-1] = 0; ++s; seen = 0;
            if (c && eq(s, "boot") && !boot_seen) { boot_seen = 1; section = 1; }
            else if (t && eq(s, "theme") && !theme_seen) { theme_seen = 1; section = 3; }
            else if (c && length(s) > 6 && s[0]=='e' && s[1]=='n' && s[2]=='t' && s[3]=='r' && s[4]=='y' && s[5]==':') {
                s += 6;
                if (!identifier(s) || c->count == BM_MAX_ENTRIES) return line_no;
                for (unsigned i=0; i<c->count; ++i) if (eq(s,c->entries[i].id)) return line_no;
                e = &c->entries[c->count++]; copy(e->id,sizeof(e->id),s); section = 2;
            } else return line_no;
            continue;
        }
        char *v = s;
        while (*v && *v != '=') ++v;
        if (!*v || !section) return line_no;
        *v++ = 0; s = trim(s); v = trim(v);
        unsigned bit = 0; int ok = 0;
#define FIELD(key, flag, expression) if (eq(s,key)) { bit=flag; ok=(expression); }
        if (section == 1) {
            FIELD("title",1, *v && copy(c->title,sizeof(c->title),v))
            else FIELD("default",2,identifier(v) && copy(c->default_id,sizeof(c->default_id),v))
            else FIELD("timeout",4,number(v,0,300,&c->timeout))
            else FIELD("theme",8,bm_path_valid(v) && copy(c->theme,sizeof(c->theme),v))
        } else if (section == 2) {
            FIELD("title",1,*v && copy(e->title,sizeof(e->title),v))
            else FIELD("subtitle",2,copy(e->subtitle,sizeof(e->subtitle),v))
            else FIELD("path",4,(!*v || bm_path_valid(v)) && copy(e->path,sizeof(e->path),v))
            else FIELD("options",8,copy(e->options,sizeof(e->options),v))
            else FIELD("action",16,eq(v,"efi") || eq(v,"reboot") || eq(v,"shutdown"))
            if (bit == 16 && ok) e->action = eq(v,"reboot") ? BM_REBOOT : eq(v,"shutdown") ? BM_SHUTDOWN : BM_EFI;
        } else {
            FIELD("background",1,color(v,&t->background))
            else FIELD("surface",2,color(v,&t->surface))
            else FIELD("foreground",4,color(v,&t->foreground))
            else FIELD("muted",8,color(v,&t->muted))
            else FIELD("accent",16,color(v,&t->accent))
            else FIELD("wallpaper",32,(!*v || bm_path_valid(v)) && copy(t->wallpaper,sizeof(t->wallpaper),v))
            else FIELD("wallpaper_dim",64,number(v,0,100,&t->wallpaper_dim))
            else FIELD("corner_radius",128,number(v,0,32,&t->corner_radius))
            else FIELD("row_height",256,number(v,64,112,&t->row_height))
        }
#undef FIELD
        if (!ok || (seen & bit)) return line_no;
        seen |= bit;
    }
    if (t) return theme_seen ? 0 : 1;
    if (!boot_seen || !c->count) return line_no ? line_no : 1;
    unsigned found = !c->default_id[0];
    for (unsigned i=0; i<c->count; ++i) {
        e = &c->entries[i];
        if (!e->title[0] || (e->action == BM_EFI && !e->path[0]) ||
            (e->action != BM_EFI && (e->path[0] || e->options[0]))) return line_no;
        if (eq(e->id,c->default_id)) { c->selected=i; found=1; }
    }
    if (!c->default_id[0]) copy(c->default_id,sizeof(c->default_id),c->entries[0].id);
    return found ? 0 : line_no;
}
unsigned bm_parse_config(const char *data, size_t size, BMConfig *c) {
    bm_config_defaults(c); return parse(data,size,c,0);
}
unsigned bm_parse_theme(const char *data, size_t size, BMTheme *t) {
    bm_theme_defaults(t); return parse(data,size,0,t);
}
