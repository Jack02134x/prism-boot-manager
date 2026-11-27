#include <efi.h>
#include <efilib.h>
#include "config.h"
#include "graphics.h"

static EFI_FILE_HANDLE root;
static EFI_HANDLE device, self;
static BMConfig config;
static BMTheme theme;
static BMGraphics graphics;
static unsigned char *wallpaper_data;
static UINTN wallpaper_size;
static char message[256];
static int graphical;

static void debug(const char *s) {
#ifdef BM_DEBUG
    while(*s) __asm__ volatile("outb %0, %1" :: "a"((unsigned char)*s++), "Nd"((unsigned short)0xe9));
#else
    (void)s;
#endif
}
static void wide(const char *s,CHAR16 *out,UINTN cap,int path) {
    UINTN i=0;
    while(s[i] && i+1<cap) { out[i]=(path && s[i]=='/')?'\\':(unsigned char)s[i]; ++i; }
    out[i]=0;
}
static void status_message(const CHAR16 *prefix,EFI_STATUS status) {
    CHAR16 tmp[256]; SPrint(tmp,sizeof(tmp),L"%s: %r",prefix,status);
    UINTN i=0; while(tmp[i] && i<sizeof(message)-1) { message[i]=(char)tmp[i]; ++i; } message[i]=0;
    debug(message); debug("\n");
}
static void parse_message(const char *name,unsigned line) {
    CHAR16 n[64],tmp[256]; wide(name,n,64,0);
    SPrint(tmp,sizeof(tmp),L"%s: invalid configuration near line %u. Timer canceled.",n,line);
    UINTN i=0; while(tmp[i] && i<sizeof(message)-1) { message[i]=(char)tmp[i]; ++i; } message[i]=0;
    debug(message); debug("\n");
}
static EFI_STATUS read_file(const char *path,UINTN limit,unsigned char **data,UINTN *size) {
    CHAR16 name[256]; EFI_FILE_HANDLE file=0;
    wide(path,name,256,1);
    EFI_STATUS st=uefi_call_wrapper(root->Open,5,root,&file,name,EFI_FILE_MODE_READ,0);
    if(EFI_ERROR(st)) return st;
    EFI_FILE_INFO *info=LibFileInfo(file);
    if(!info) { uefi_call_wrapper(file->Close,1,file); return EFI_DEVICE_ERROR; }
    UINT64 length=info->FileSize;
    int directory=(info->Attribute&EFI_FILE_DIRECTORY)!=0;
    FreePool(info);
    if(directory || !length || length>limit) { uefi_call_wrapper(file->Close,1,file); return EFI_BAD_BUFFER_SIZE; }
    *data=AllocatePool((UINTN)length+1);
    if(!*data) { uefi_call_wrapper(file->Close,1,file); return EFI_OUT_OF_RESOURCES; }
    *size=(UINTN)length;
    st=uefi_call_wrapper(file->Read,3,file,size,*data);
    uefi_call_wrapper(file->Close,1,file);
    if(EFI_ERROR(st) || *size!=length) { FreePool(*data); *data=0; return EFI_DEVICE_ERROR; }
    (*data)[*size]=0; return EFI_SUCCESS;
}
static void init_graphics(void) {
    EFI_STATUS st=bm_graphics_init(&graphics);
    graphical=!EFI_ERROR(st);
    if(graphical && wallpaper_data) bm_wallpaper(&graphics,wallpaper_data,wallpaper_size);
    uefi_call_wrapper(ST->ConOut->EnableCursor,2,ST->ConOut,FALSE);
}
static void draw(unsigned selected,int countdown) {
    if(graphical) bm_draw(&graphics,&config,&theme,selected,countdown,message);
    else {
        uefi_call_wrapper(ST->ConOut->ClearScreen,1,ST->ConOut);
        CHAR16 title[128]; wide(config.title,title,128,0); Print(L"%s\r\n\r\n",title);
        for(unsigned i=0;i<config.count;++i) {
            wide(config.entries[i].title,title,128,0);
            Print(L"%s %s\r\n",i==selected?L">":L" ",title);
        }
        wide(message,title,128,0);
        Print(L"\r\nUp/Down: choose   Enter: boot   Esc: cancel timer\r\n%s\r\n",title);
        if(countdown>0) Print(L"Automatic boot in %d seconds\r\n",countdown);
    }
}
static void launch(BMEntry *e) {
    if(e->action==BM_REBOOT || e->action==BM_SHUTDOWN) {
        debug(e->action==BM_REBOOT?"ACTION reboot\n":"ACTION shutdown\n");
        uefi_call_wrapper(RT->ResetSystem,4,e->action==BM_REBOOT?EfiResetCold:EfiResetShutdown,EFI_SUCCESS,0,0);
        status_message(L"Firmware reset returned",EFI_UNSUPPORTED); return;
    }
    CHAR16 path[256]; wide(e->path,path,256,1);
    EFI_DEVICE_PATH *dp=FileDevicePath(device,path);
    if(!dp) { status_message(L"Device path",EFI_OUT_OF_RESOURCES); return; }
    EFI_HANDLE child=0;
    debug("LOAD "); debug(e->path); debug("\n");
    EFI_STATUS st=uefi_call_wrapper(BS->LoadImage,6,FALSE,self,dp,0,0,&child);
    FreePool(dp);
    if(EFI_ERROR(st)) {
        /* A security violation can still return a loaded image handle. */
        if(child) uefi_call_wrapper(BS->UnloadImage,1,child);
        status_message(L"Cannot load entry",st); return;
    }
    CHAR16 options[512]; wide(e->options,options,512,0);
    EFI_LOADED_IMAGE *loaded=0;
    st=uefi_call_wrapper(BS->HandleProtocol,3,child,&LoadedImageProtocol,(void**)&loaded);
    if(EFI_ERROR(st)) { uefi_call_wrapper(BS->UnloadImage,1,child); status_message(L"Loaded image",st); return; }
    if(e->options[0]) { loaded->LoadOptions=options; loaded->LoadOptionsSize=(StrLen(options)+1)*sizeof(CHAR16); }
    bm_graphics_free(&graphics);
    uefi_call_wrapper(ST->ConOut->ClearScreen,1,ST->ConOut);
    uefi_call_wrapper(ST->ConOut->EnableCursor,2,ST->ConOut,TRUE);
    uefi_call_wrapper(BS->SetWatchdogTimer,4,300,0,0,0);
    debug("START\n");
    st=uefi_call_wrapper(BS->StartImage,3,child,0,0);
    /* Returning applications are unloaded by StartImage/Exit. */
    uefi_call_wrapper(BS->SetWatchdogTimer,4,0,0,0,0);
    debug("RETURN\n");
    status_message(L"Entry returned",st);
    init_graphics();
}
EFI_STATUS efi_main(EFI_HANDLE image,EFI_SYSTEM_TABLE *system) {
    InitializeLib(image,system); self=image;
    debug("BOOTMANAGER start\n");
    uefi_call_wrapper(BS->SetWatchdogTimer,4,0,0,0,0);
    EFI_LOADED_IMAGE *loaded=0; EFI_FILE_IO_INTERFACE *fs=0;
    EFI_STATUS st=uefi_call_wrapper(BS->HandleProtocol,3,image,&LoadedImageProtocol,(void**)&loaded);
    if(EFI_ERROR(st)) return st;
    device=loaded->DeviceHandle;
    st=uefi_call_wrapper(BS->HandleProtocol,3,device,&FileSystemProtocol,(void**)&fs);
    if(EFI_ERROR(st)) return st;
    st=uefi_call_wrapper(fs->OpenVolume,2,fs,&root);
    if(EFI_ERROR(st)) return st;
    unsigned char *data=0; UINTN size=0;
    st=read_file("/EFI/BootManager/boot.ini",BM_MAX_CONFIG,&data,&size);
    unsigned bad=0;
    if(!EFI_ERROR(st)) { bad=bm_parse_config((char*)data,size,&config); FreePool(data); }
    if(EFI_ERROR(st) || bad) {
        const char fallback[]="[boot]\ntitle = Configuration needs attention\n[entry:restart]\ntitle = Restart\naction = reboot\n[entry:poweroff]\ntitle = Power off\naction = shutdown\n";
        bm_parse_config(fallback,sizeof(fallback)-1,&config);
        if(bad) parse_message("boot.ini",bad); else status_message(L"Cannot read boot.ini",st);
    }
    bm_theme_defaults(&theme);
    st=read_file(config.theme,BM_MAX_CONFIG,&data,&size);
    if(!EFI_ERROR(st)) {
        unsigned line=bm_parse_theme((char*)data,size,&theme); FreePool(data);
        if(line) { bm_theme_defaults(&theme); if(!message[0]) parse_message("theme.ini",line); }
    } else if(!message[0]) status_message(L"Cannot read theme.ini",st);
    if(theme.wallpaper[0]) {
        st=read_file(theme.wallpaper,16*1024*1024,&wallpaper_data,&wallpaper_size);
        if(EFI_ERROR(st) && !message[0]) status_message(L"Cannot read wallpaper",st);
    }
    init_graphics();
    if(wallpaper_data && !bm_wallpaper(&graphics,wallpaper_data,wallpaper_size) && !message[0])
        status_message(L"Wallpaper must be a 24-bit BMP",EFI_UNSUPPORTED);
    unsigned selected=config.selected;
    int countdown=message[0]?0:(int)config.timeout;
    EFI_EVENT timer=0,events[2]; UINTN event_count=1;
    events[0]=ST->ConIn->WaitForKey;
    st=uefi_call_wrapper(BS->CreateEvent,5,EVT_TIMER,TPL_APPLICATION,0,0,&timer);
    if(!EFI_ERROR(st)) {
        st=uefi_call_wrapper(BS->SetTimer,3,timer,TimerPeriodic,10000000ULL);
        if(!EFI_ERROR(st)) { events[1]=timer; event_count=2; }
        else { uefi_call_wrapper(BS->CloseEvent,1,timer); timer=0; countdown=0; }
    } else countdown=0;
    debug("MENU ready\n");
    draw(selected,countdown);
    for(;;) {
        UINTN index=0;
        st=uefi_call_wrapper(BS->WaitForEvent,3,event_count,events,&index);
        if(EFI_ERROR(st)) break;
        if(index==1) {
            if(countdown>0) { --countdown; if(!countdown) launch(&config.entries[selected]); draw(selected,countdown); }
            continue;
        }
        EFI_INPUT_KEY key;
        st=uefi_call_wrapper(ST->ConIn->ReadKeyStroke,2,ST->ConIn,&key);
        if(EFI_ERROR(st)) continue;
        countdown=0;
        if(key.ScanCode==SCAN_UP) selected=selected?selected-1:config.count-1;
        else if(key.ScanCode==SCAN_DOWN) selected=(selected+1)%config.count;
        else if(key.ScanCode==SCAN_HOME) selected=0;
        else if(key.ScanCode==SCAN_END) selected=config.count-1;
        else if(key.UnicodeChar=='\r') launch(&config.entries[selected]);
        draw(selected,countdown);
    }
    if(timer) uefi_call_wrapper(BS->CloseEvent,1,timer);
    bm_graphics_free(&graphics);
    if(wallpaper_data) FreePool(wallpaper_data);
    uefi_call_wrapper(root->Close,1,root);
    return st;
}
