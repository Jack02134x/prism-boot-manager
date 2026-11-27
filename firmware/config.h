#ifndef BM_CONFIG_H
#define BM_CONFIG_H
#include <stddef.h>
#include <stdint.h>

#define BM_MAX_ENTRIES 32
#define BM_MAX_CONFIG 65536
typedef enum { BM_EFI, BM_REBOOT, BM_SHUTDOWN } BMAction;
typedef struct {
    char id[32], title[64], subtitle[128], path[256], options[512];
    BMAction action;
} BMEntry;
typedef struct {
    char title[64], default_id[32], theme[256];
    unsigned timeout, count, selected;
    BMEntry entries[BM_MAX_ENTRIES];
} BMConfig;
typedef struct {
    uint32_t background, surface, foreground, muted, accent;
    char wallpaper[256];
    unsigned wallpaper_dim, corner_radius, row_height;
} BMTheme;

void bm_config_defaults(BMConfig *cfg);
void bm_theme_defaults(BMTheme *theme);
/* Return 0 on success, or a one-based line number on error. */
unsigned bm_parse_config(const char *data, size_t size, BMConfig *cfg);
unsigned bm_parse_theme(const char *data, size_t size, BMTheme *theme);
int bm_path_valid(const char *s);
#endif
