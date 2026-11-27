#include "graphics.h"
#include "font.h"

static uint32_t mix(uint32_t a, uint32_t b, unsigned alpha) {
    unsigned r = (((a>>16)&255)*(255-alpha)+((b>>16)&255)*alpha)/255;
    unsigned g = (((a>>8)&255)*(255-alpha)+((b>>8)&255)*alpha)/255;
    unsigned bl = ((a&255)*(255-alpha)+(b&255)*alpha)/255;
    return (r<<16)|(g<<8)|bl;
}
static void pixel(BMGraphics *g, int x, int y, uint32_t color) {
    if (x<0 || y<0 || (unsigned)x>=g->width || (unsigned)y>=g->height) return;
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL *p = &g->pixels[y*g->width+x];
    p->Red = (color>>16)&255; p->Green = (color>>8)&255; p->Blue = color&255; p->Reserved=0;
}
static uint32_t at(BMGraphics *g,unsigned x,unsigned y) {
    EFI_GRAPHICS_OUTPUT_BLT_PIXEL p=g->pixels[y*g->width+x];
    return ((uint32_t)p.Red<<16)|((uint32_t)p.Green<<8)|p.Blue;
}
static void rounded(BMGraphics *g,int x,int y,int w,int h,int r,uint32_t color) {
    if (r>w/2) r=w/2;
    if (r>h/2) r=h/2;
    for(int j=0;j<h;++j) for(int i=0;i<w;++i) {
        int dx = i<r ? r-i-1 : i>=w-r ? i-(w-r) : 0;
        int dy = j<r ? r-j-1 : j>=h-r ? j-(h-r) : 0;
        if(dx*dx+dy*dy<=r*r) pixel(g,x+i,y+j,color);
    }
}
static void text(BMGraphics *g,int x,int y,const char *s,const Font *font,uint32_t color,int max_width) {
    int end=x+max_width;
    for(;*s;++s) {
        unsigned code=(unsigned char)*s;
        if(code<32 || code>126) code='?';
        Glyph gl=font->glyphs[code-32];
        if(x+(int)gl.width>end) break;
        for(unsigned j=0;j<font->height;++j) for(unsigned i=0;i<gl.width;++i) {
            unsigned alpha=font->pixels[gl.offset+j*gl.width+i];
            int px=x+(int)i,py=y+(int)j;
            if(alpha && px>=0 && py>=0 && (unsigned)px<g->width && (unsigned)py<g->height)
                pixel(g,px,py,mix(at(g,px,py),color,alpha));
        }
        x+=gl.advance;
    }
}
static void decimal(unsigned n,char *s) {
    char tmp[12]; unsigned i=0;
    do { tmp[i++]=(char)('0'+n%10); n/=10; } while(n);
    unsigned j=0; while(i) s[j++]=tmp[--i]; s[j]=0;
}
EFI_STATUS bm_graphics_init(BMGraphics *g) {
    SetMem(g,sizeof(*g),0);
    EFI_GUID guid=EFI_GRAPHICS_OUTPUT_PROTOCOL_GUID;
    EFI_STATUS st=uefi_call_wrapper(BS->LocateProtocol,3,&guid,0,(void**)&g->gop);
    if(EFI_ERROR(st)) return st;
    /* Prefer a predictable desktop-sized mode; retain the current mode otherwise. */
    for(UINT32 i=0;i<g->gop->Mode->MaxMode;++i) {
        EFI_GRAPHICS_OUTPUT_MODE_INFORMATION *info=0; UINTN size=0;
        st=uefi_call_wrapper(g->gop->QueryMode,4,g->gop,i,&size,&info);
        if(EFI_ERROR(st)) continue;
        int match=info->HorizontalResolution==1280 && info->VerticalResolution==800;
        FreePool(info);
        if(match) { uefi_call_wrapper(g->gop->SetMode,2,g->gop,i); break; }
    }
    g->width=g->gop->Mode->Info->HorizontalResolution;
    g->height=g->gop->Mode->Info->VerticalResolution;
    if(g->width<640 || g->height<480 || g->width>4096 || g->height>2160) return EFI_UNSUPPORTED;
    g->pixels=AllocatePool((UINTN)g->width*g->height*sizeof(*g->pixels));
    return g->pixels ? EFI_SUCCESS : EFI_OUT_OF_RESOURCES;
}
void bm_graphics_free(BMGraphics *g) { if(g->pixels) FreePool(g->pixels); g->pixels=0; }
static uint32_t le32(const unsigned char *p) { return (uint32_t)p[0]|((uint32_t)p[1]<<8)|((uint32_t)p[2]<<16)|((uint32_t)p[3]<<24); }
int bm_wallpaper(BMGraphics *g,const unsigned char *d,size_t size) {
    if(size<54 || d[0]!='B' || d[1]!='M' || le32(d+14)!=40 ||
       d[26]!=1 || d[27] || d[28]!=24 || d[29] || le32(d+30)) return 0;
    uint32_t w=le32(d+18),rawh=le32(d+22),offset=le32(d+10);
    int top_down=(rawh & 0x80000000U)!=0;
    uint32_t h=top_down ? (~rawh+1) : rawh;
    if(!w || !h || w>4096 || h>4096 || offset<54 || offset>size) return 0;
    uint32_t stride=(w*3+3)&~3U;
    if((size_t)h*stride>size-offset) return 0;
    g->wallpaper=d; g->wallpaper_width=w; g->wallpaper_height=h;
    g->wallpaper_stride=stride; g->wallpaper_offset=offset; g->wallpaper_top_down=top_down;
    return 1;
}
void bm_draw(BMGraphics *g,const BMConfig *c,const BMTheme *t,unsigned selected,int countdown,const char *message) {
    unsigned w=g->width,h=g->height;
    unsigned cropw=0,croph=0;
    if(g->wallpaper) {
        cropw=g->wallpaper_width; croph=g->wallpaper_height;
        if((uint64_t)cropw*h>(uint64_t)croph*w) cropw=(unsigned)((uint64_t)croph*w/h);
        else croph=(unsigned)((uint64_t)cropw*h/w);
    }
    for(unsigned y=0;y<h;++y) for(unsigned x=0;x<w;++x) {
        uint32_t bg;
        if(g->wallpaper) {
            unsigned sx=(g->wallpaper_width-cropw)/2+(uint64_t)x*cropw/w;
            unsigned sy=(g->wallpaper_height-croph)/2+(uint64_t)y*croph/h;
            if(!g->wallpaper_top_down) sy=g->wallpaper_height-1-sy;
            const unsigned char *p=g->wallpaper+g->wallpaper_offset+sy*g->wallpaper_stride+sx*3;
            bg=mix(((uint32_t)p[2]<<16)|((uint32_t)p[1]<<8)|p[0],0,t->wallpaper_dim*255/100);
        } else {
            int dx=(int)x-(int)w*4/5,dy=(int)y-(int)h/4;
            unsigned distance=(unsigned)(dx*dx+dy*dy),radius=w*w/2;
            unsigned glow=distance<radius ? (radius-distance)*26/radius : 0;
            bg=mix(t->background,t->accent,glow);
        }
        pixel(g,x,y,bg);
    }
    int margin=(int)w/12,top=h>=700?164:112;
    int menu_width=w>=1000?(int)w*3/5:(int)w-2*margin;
    if(menu_width>800) menu_width=800;
    rounded(g,margin,40,32,32,9,t->accent);
    text(g,margin+8,42,"P",&font_22,t->background,26);
    text(g,margin+46,45,"PRISM BOOT MANAGER",&font_16,t->foreground,220);
    text(g,(int)w-margin-122,45,"UEFI / x86_64",&font_16,t->muted,150);
    text(g,margin,top-12,c->title,&font_38,t->foreground,(int)w-2*margin);
    text(g,margin,top+46,"Choose an entry to continue.",&font_16,t->muted,menu_width);
    int start=top+96,row=(int)t->row_height,gap=12;
    unsigned visible=(h-108-(unsigned)start)/(unsigned)(row+gap);
    if(!visible) visible=1;
    unsigned first=selected>=visible?selected-visible+1:0;
    for(unsigned i=first;i<c->count && i<first+visible;++i) {
        int y=start+(int)(i-first)*(row+gap),active=i==selected;
        uint32_t surface=active?mix(t->surface,t->accent,28):t->surface;
        rounded(g,margin,y,menu_width,row,t->corner_radius,active?t->accent:surface);
        if(active) rounded(g,margin+1,y+1,menu_width-2,row-2,t->corner_radius,surface);
        rounded(g,margin+18,y+(row-38)/2,38,38,10,active?t->accent:mix(t->surface,t->foreground,18));
        char num[12]; decimal(i+1,num);
        text(g,margin+29,y+(row-28)/2,num,&font_16,active?t->background:t->muted,30);
        int ty=y+(row-53)/2;
        text(g,margin+72,ty,c->entries[i].title,&font_22,t->foreground,menu_width-136);
        text(g,margin+72,ty+30,c->entries[i].subtitle,&font_16,t->muted,menu_width-136);
        if(active) text(g,margin+menu_width-37,y+(row-28)/2,">",&font_22,t->accent,30);
    }
    if(w>=1100) {
        int x=margin+menu_width+44;
        text(g,x,start+12,"MAKE IT YOURS",&font_16,t->accent,(int)w-x-margin);
        text(g,x,start+48,"Your machine.",&font_22,t->foreground,(int)w-x-20);
        text(g,x,start+78,"Your choice.",&font_22,t->foreground,(int)w-x-20);
        text(g,x,start+129,"Configured with plain text.",&font_16,t->muted,(int)w-x-20);
    }
    int footer=(int)h-72;
    text(g,margin,footer,"Up / Down  Choose     Enter  Boot     Esc  Cancel timer",&font_16,t->muted,(int)w-2*margin);
    if(message && *message) text(g,margin,footer-35,message,&font_16,t->accent,(int)w-2*margin);
    else if(countdown>0) {
        char s[12]; decimal((unsigned)countdown,s);
        text(g,margin,footer-35,"Automatic boot in",&font_16,t->accent,150);
        text(g,margin+140,footer-35,s,&font_16,t->accent,60);
        text(g,margin+185,footer-35,"seconds. Any key cancels.",&font_16,t->muted,300);
    } else if(c->count>visible) text(g,margin,footer-35,"More entries: use Up / Down to scroll",&font_16,t->muted,500);
    uefi_call_wrapper(g->gop->Blt,10,g->gop,g->pixels,EfiBltBufferToVideo,0,0,0,0,w,h,0);
}
