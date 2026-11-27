#ifndef BM_GRAPHICS_H
#define BM_GRAPHICS_H
#include <efi.h>
#include <efilib.h>
#include "config.h"
typedef struct {
    EFI_GRAPHICS_OUTPUT_PROTOCOL *gop;
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL *pixels;
    unsigned width, height;
    const unsigned char *wallpaper;
    unsigned wallpaper_width, wallpaper_height, wallpaper_stride, wallpaper_offset;
    int wallpaper_top_down;
} BMGraphics;
EFI_STATUS bm_graphics_init(BMGraphics *g);
void bm_graphics_free(BMGraphics *g);
int bm_wallpaper(BMGraphics *g, const unsigned char *data, size_t size);
void bm_draw(BMGraphics *g, const BMConfig *c, const BMTheme *t,
             unsigned selected, int countdown, const char *message);
#endif
