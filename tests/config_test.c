#include "../firmware/config.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

int main(void) {
    BMConfig c; BMTheme t;
    const char *valid="[boot]\ndefault=b\ntimeout=12\n[entry:a]\ntitle=Linux\npath=/EFI/Linux/linux.efi\noptions=root=UUID=abc quiet\n[entry:b]\ntitle=Off\naction=shutdown\n";
    assert(!bm_parse_config(valid,strlen(valid),&c));
    assert(c.count==2 && c.selected==1 && c.timeout==12);
    assert(!strcmp(c.entries[0].options,"root=UUID=abc quiet"));
    const char *bad[]={
        "", "[boot]\n", "[boot]\ntimeout=-1\n", "[boot]\ntimeout=9999999999999\n",
        "[boot]\n[entry:a]\ntitle=A\npath=relative.efi\n",
        "[boot]\ndefault=absent\n[entry:a]\ntitle=A\naction=reboot\n",
        "[boot]\n[entry:a]\ntitle=A\ntitle=B\naction=reboot\n",
        "[boot]\n[entry:a]\ntitle=A\naction=unknown\n",
        "[boot]\n[entry:a]\ntitle=A\naction=reboot\n[entry:a]\ntitle=B\naction=reboot\n",
        "[boot]\n[boot]\n[entry:a]\ntitle=A\naction=reboot\n",
        "[boot]\n[entry:a]\ntitle=A\npath=/EFI/../evil.efi\n",
        "[boot]\n[entry:a]\ntitle=A\naction=reboot\noptions=bad\n",
        "[DEFAULT]\ntimeout=5\n", "[boot]\nunknown=value\n"
    };
    for(unsigned i=0;i<sizeof(bad)/sizeof(bad[0]);++i) assert(bm_parse_config(bad[i],strlen(bad[i]),&c));
    const char *theme="[theme]\naccent=#ABC123\nwallpaper=/EFI/BootManager/wallpaper.bmp\nrow_height=100\n";
    assert(!bm_parse_theme(theme,strlen(theme),&t));assert(t.accent==0xabc123 && t.row_height==100);
    const char *bad_theme[]={"[theme]\naccent=#GG0000\n","[theme]\nrow_height=1\n","[theme]\nwallpaper_dim=101\n","[theme]\ncorner_radius=33\n","[theme]\naccent=#FFFFFF\naccent=#000000\n"};
    for(unsigned i=0;i<sizeof(bad_theme)/sizeof(bad_theme[0]);++i) assert(bm_parse_theme(bad_theme[i],strlen(bad_theme[i]),&t));
    assert(bm_path_valid("\\EFI\\Microsoft\\Boot\\bootmgfw.efi"));
    assert(!bm_path_valid("/EFI//bad.efi"));assert(!bm_path_valid("/EFI/./bad.efi"));
    /* Untrusted configuration bytes: exercise bounds under ASan/UBSan. */
    unsigned state=42; char noise[2048];
    for(unsigned iteration=0;iteration<20000;++iteration) {
        size_t n=iteration%sizeof(noise);
        for(size_t i=0;i<n;++i) { state=state*1664525U+1013904223U;noise[i]=(char)(state>>24); }
        bm_parse_config(noise,n,&c);bm_parse_theme(noise,n,&t);
    }
    char many[8192]="[boot]\n";
    for(unsigned i=0;i<32;++i) { char line[100];snprintf(line,sizeof(line),"[entry:e%u]\ntitle=Entry\naction=reboot\n",i);strcat(many,line); }
    assert(!bm_parse_config(many,strlen(many),&c));assert(c.count==32);
    strcat(many,"[entry:overflow]\ntitle=Overflow\naction=reboot\n");
    assert(bm_parse_config(many,strlen(many),&c));
    puts("C config parser: validation, limits and 20,000 malformed inputs passed.");
    return 0;
}
