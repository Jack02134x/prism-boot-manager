"""Run with python3 -m settings.app, or make settings."""
from __future__ import annotations
import argparse
import configparser
from pathlib import Path
import subprocess
import sys
import tempfile
import tkinter as tk
from tkinter import colorchooser, filedialog, messagebox, ttk
from PIL import Image, ImageDraw, ImageFont, ImageOps, ImageTk
from .model import COLORS, Configuration, Entry, ROOT

BG='#101521'; PANEL='#182131'; FG='#F3F5FA'; MUTED='#9BAAC0'; ACCENT='#89B4FA'

class App(tk.Tk):
    def __init__(self, directory=ROOT/'config'):
        super().__init__()
        self.withdraw()
        self.model=Configuration.load(directory)
        self.current=0; self.loading=False; self.dirty=False; self.pending=None
        self.wallpaper_cache=None; self.wallpaper_key=None
        self.title('Prism Boot Manager')
        self.geometry('1240x850'); self.minsize(1040,760); self.configure(bg=BG)
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.style()
        header=ttk.Frame(self,padding=(28,22)); header.pack(fill='x')
        ttk.Label(header,text='Prism Boot Manager',font=('Roboto',24,'bold')).pack(side='left')
        ttk.Label(header,text='YOUR BOOT. YOUR WAY.',foreground=MUTED).pack(side='right')
        body=ttk.Frame(self,padding=(28,0,28,12)); body.pack(fill='both',expand=True)
        controls=ttk.Frame(body,width=390); controls.pack(side='left',fill='y',padx=(0,24)); controls.pack_propagate(False)
        self.tabs=ttk.Notebook(controls); self.tabs.pack(fill='both',expand=True)
        entries=self.scroll_tab('Boot entries'); appearance=self.scroll_tab('Appearance');behavior=self.scroll_tab('Behavior')
        self.entry_list=tk.Listbox(entries,height=4,bg=PANEL,fg=FG,selectbackground='#2D4566',selectforeground=FG,
                                   highlightthickness=0,bd=0,activestyle='none',font=('Roboto',12),exportselection=False)
        self.entry_list.pack(fill='x',pady=(0,8)); self.entry_list.bind('<<ListboxSelect>>',self.select)
        buttons=ttk.Frame(entries);buttons.pack(fill='x',pady=(0,10))
        for title,fn in [('Add',self.add),('Remove',self.remove),('Up',lambda:self.move(-1)),('Down',lambda:self.move(1))]:
            ttk.Button(buttons,text=title,command=fn,width=7).pack(side='left',padx=(0,5))
        self.entry_vars={}
        for name,label in [('id','Entry ID'),('title','Name'),('subtitle','Description'),('action','Action'),('path','EFI program path'),('options','Load options')]:
            var=tk.StringVar(); self.entry_vars[name]=var
            self.field(entries,label,var,('efi','reboot','shutdown') if name=='action' else None)
            var.trace_add('write',self.entry_changed)
        ttk.Label(entries,text='EFI paths start at the root of the boot partition. Restart and power-off actions use an empty path and options.',foreground=MUTED,wraplength=310).pack(anchor='w',pady=(12,0))
        ttk.Label(behavior,text='Make yourself at home',font=('Roboto',15,'bold')).pack(anchor='w',pady=(0,14))
        self.boot_vars={key:tk.StringVar(value=value) for key,value in self.model.boot.items()}
        self.field(behavior,'Menu heading',self.boot_vars['title'])
        self.default_box=self.field(behavior,'Default entry',self.boot_vars['default'],[e.id for e in self.model.entries])
        self.field(behavior,'Automatic boot after seconds (0 = off)',self.boot_vars['timeout'])
        for var in self.boot_vars.values(): var.trace_add('write',self.boot_changed)
        ttk.Label(behavior,text='Pressing any key at the boot menu cancels the countdown. A timeout of zero waits for your choice.',foreground=MUTED,wraplength=310).pack(anchor='w',pady=(14,0))
        self.theme_vars={key:tk.StringVar(value=value) for key,value in self.model.theme.items()}
        ttk.Label(appearance,text='Color palette',font=('Roboto',15,'bold')).pack(anchor='w',pady=(0,14))
        for key in COLORS:
            row=ttk.Frame(appearance);row.pack(fill='x',pady=5)
            ttk.Label(row,text=key.capitalize(),width=12).pack(side='left')
            ttk.Entry(row,textvariable=self.theme_vars[key],width=12).pack(side='left',padx=(0,8))
            ttk.Button(row,text='Choose',command=lambda k=key:self.pick_color(k)).pack(side='right')
        ttk.Separator(appearance).pack(fill='x',pady=18)
        ttk.Label(appearance,text='Wallpaper',font=('Roboto',15,'bold')).pack(anchor='w',pady=(0,8))
        ttk.Label(appearance,textvariable=self.theme_vars['wallpaper'],foreground=MUTED,wraplength=320).pack(anchor='w')
        row=ttk.Frame(appearance);row.pack(fill='x',pady=10)
        ttk.Button(row,text='Import image...',command=self.import_wallpaper).pack(side='left')
        ttk.Button(row,text='Clear',command=lambda:self.theme_vars['wallpaper'].set('')).pack(side='left',padx=8)
        ttk.Label(appearance,text='PNG, JPEG and other supported images are converted to a firmware-ready BMP.',foreground=MUTED,wraplength=320).pack(anchor='w',pady=(0,18))
        for key,label in [('wallpaper_dim','Wallpaper dimming (0-100)'),('corner_radius','Corner radius (0-32 px)'),('row_height','Menu row height (64-112 px)')]:
            self.field(appearance,label,self.theme_vars[key])
        for var in self.theme_vars.values(): var.trace_add('write',self.theme_changed)
        preview=ttk.Frame(body);preview.pack(side='left',fill='both',expand=True)
        ttk.Label(preview,text='THE BOOT SCREEN',foreground=MUTED).pack(anchor='w',pady=(6,14))
        self.canvas=tk.Canvas(preview,bg=BG,highlightthickness=1,highlightbackground='#2C3748')
        self.canvas.pack(fill='both',expand=True); self.canvas.bind('<Configure>',lambda e:self.schedule_preview())
        ttk.Label(preview,text='Visual preview. Launch the UEFI VM to test the actual firmware menu.',foreground=MUTED,wraplength=650).pack(anchor='w',pady=12)
        ttk.Button(preview,text='Launch UEFI preview',command=self.run_vm).pack(anchor='w',pady=(0,12))
        self.status=tk.StringVar(value=f'Editing {self.model.directory}')
        footer=ttk.Frame(self,padding=(28,12,28,20));footer.pack(fill='x')
        ttk.Label(footer,textvariable=self.status,foreground=MUTED,wraplength=640).pack(side='left')
        ttk.Button(footer,text='Open folder...',command=self.open_folder).pack(side='right',padx=(8,0))
        ttk.Button(footer,text='Export EFI folder...',command=self.export).pack(side='right',padx=(8,0))
        ttk.Button(footer,text='Save changes',command=self.save,style='Accent.TButton').pack(side='right')
        self.refresh_list(); self.load_entry(); self.deiconify(); self.schedule_preview()

    def style(self):
        s=ttk.Style(self);s.theme_use('clam')
        s.configure('.',background=BG,foreground=FG,font=('Roboto',11),borderwidth=0)
        s.configure('TEntry',fieldbackground=PANEL,foreground=FG,insertcolor=FG,padding=5)
        s.configure('TCombobox',fieldbackground=PANEL,background=PANEL,foreground=FG,padding=4)
        s.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',FG)])
        s.configure('TButton',background='#253249',padding=(10,8))
        s.map('TButton',background=[('active','#354C6D')])
        s.configure('Accent.TButton',background=ACCENT,foreground=BG)
        s.map('Accent.TButton',background=[('active','#B1CEFF')])
        s.configure('TNotebook',background=BG)
        s.configure('TNotebook.Tab',background=PANEL,padding=(8,10))
        s.map('TNotebook.Tab',background=[('selected','#2D4566')])
        self.option_add('*TCombobox*Listbox.background',PANEL)
        self.option_add('*TCombobox*Listbox.foreground',FG)

    def field(self,parent,label,var,choices=None):
        ttk.Label(parent,text=label,foreground=MUTED).pack(anchor='w',pady=(5,2))
        widget=ttk.Entry(parent,textvariable=var) if choices is None else ttk.Combobox(parent,textvariable=var,values=choices,state='readonly')
        widget.pack(fill='x');return widget

    def scroll_tab(self,label):
        tab=ttk.Frame(self.tabs);self.tabs.add(tab,text=label)
        canvas=tk.Canvas(tab,bg=BG,highlightthickness=0,width=350)
        bar=ttk.Scrollbar(tab,orient='vertical',command=canvas.yview)
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        content=ttk.Frame(canvas,padding=14);window=canvas.create_window(0,0,window=content,anchor='nw')
        content.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(window,width=e.width))
        return content

    def refresh_list(self):
        self.entry_list.delete(0,'end')
        for e in self.model.entries: self.entry_list.insert('end','  '+e.title)
        self.entry_list.selection_set(self.current);self.entry_list.see(self.current)
        self.default_box.configure(values=[e.id for e in self.model.entries])

    def load_entry(self):
        self.loading=True
        for key,var in self.entry_vars.items(): var.set(getattr(self.model.entries[self.current],key))
        self.loading=False;self.schedule_preview()

    def select(self,event=None):
        selection=self.entry_list.curselection()
        if selection and selection[0]!=self.current:
            self.current=selection[0];self.load_entry()

    def changed(self):
        self.dirty=True;self.title('Prism Boot Manager *');self.status.set('Unsaved changes');self.schedule_preview()

    def entry_changed(self,*_):
        if self.loading:return
        e=self.model.entries[self.current];old=e.id
        for key,var in self.entry_vars.items():setattr(e,key,var.get())
        if old!=e.id and self.model.boot.get('default')==old:self.boot_vars['default'].set(e.id)
        self.refresh_list();self.changed()

    def boot_changed(self,*_):
        if self.loading:return
        self.model.boot.update({key:var.get() for key,var in self.boot_vars.items()});self.changed()

    def theme_changed(self,*_):
        if self.loading:return
        self.model.theme.update({key:var.get() for key,var in self.theme_vars.items()});self.changed()

    def add(self):
        if len(self.model.entries)>=32:messagebox.showerror('Entry limit','The first version supports up to 32 entries.');return
        ids={e.id for e in self.model.entries};n=1
        while f'entry{n}' in ids:n+=1
        self.model.entries.append(Entry(f'entry{n}','New entry','Your EFI program','/EFI/Linux/linux.efi'))
        self.current=len(self.model.entries)-1;self.refresh_list();self.load_entry();self.changed()

    def remove(self):
        if len(self.model.entries)==1:messagebox.showerror('Keep one entry','The menu needs at least one entry.');return
        removed=self.model.entries.pop(self.current);self.current=min(self.current,len(self.model.entries)-1)
        if self.model.boot['default']==removed.id:self.boot_vars['default'].set(self.model.entries[self.current].id)
        self.refresh_list();self.load_entry();self.changed()

    def move(self,delta):
        other=self.current+delta
        if 0<=other<len(self.model.entries):
            entries=self.model.entries;entries[self.current],entries[other]=entries[other],entries[self.current]
            self.current=other;self.refresh_list();self.changed()

    def pick_color(self,key):
        try:color=colorchooser.askcolor(self.theme_vars[key].get(),parent=self)[1]
        except tk.TclError:color=colorchooser.askcolor(parent=self)[1]
        if color:self.theme_vars[key].set(color.upper())

    def import_wallpaper(self):
        filename=filedialog.askopenfilename(title='Choose wallpaper',filetypes=[('Images','*.png *.jpg *.jpeg *.bmp *.webp'),('All files','*')])
        if not filename:return
        try:
            self.model.import_wallpaper(filename)
            self.theme_vars['wallpaper'].set(self.model.theme['wallpaper'])
        except Exception as e:messagebox.showerror('Cannot import wallpaper',str(e))

    def save(self):
        try:self.model.save()
        except (ValueError,OSError) as e:messagebox.showerror('Cannot save',str(e));return False
        self.dirty=False;self.title('Prism Boot Manager');self.status.set('Saved. Previous config files kept as .bak.');return True

    def export(self):
        destination=filedialog.askdirectory(title='Choose a folder without an existing EFI directory')
        if not destination:return
        try:self.model.export(destination)
        except (ValueError,OSError) as e:messagebox.showerror('Cannot export',str(e));return
        self.status.set(f'Exported {destination}/EFI. Your OS EFI programs must be provided separately.')

    def run_vm(self):
        if not self.save():return
        try:
            subprocess.run(['make','all'],cwd=ROOT,check=True,capture_output=True,text=True,timeout=60)
            folder=Path(tempfile.mkdtemp(prefix='preview-',dir=ROOT/'build'))
            output=folder/'bootmanager.img'
            subprocess.run([sys.executable,str(ROOT/'tools/make_image.py'),'--config-dir',str(self.model.directory),'--output',str(output)],cwd=ROOT,check=True,capture_output=True,text=True,timeout=30)
            from tools.run_vm import command
            log=(folder/'qemu.log').open('w')
            try:subprocess.Popen(command(output,variables=folder/'OVMF_VARS.fd',debug_log=folder/'debug.log'),stdout=log,stderr=log,start_new_session=True)
            finally:log.close()
            self.status.set('UEFI preview launched. Changes need a new preview to take effect.')
        except (ValueError,OSError,subprocess.SubprocessError) as e:
            detail=getattr(e,'stderr',None) or str(e);messagebox.showerror('Cannot launch preview',detail)

    def may_discard(self):
        if not self.dirty:return True
        answer=messagebox.askyesnocancel('Unsaved changes','Save your changes first?')
        return False if answer is None else self.save() if answer else True

    def open_folder(self):
        if not self.may_discard():return
        directory=filedialog.askdirectory(title='Open folder containing boot.ini and theme.ini')
        if not directory:return
        try:model=Configuration.load(directory)
        except (ValueError,OSError,configparser.Error) as e:messagebox.showerror('Cannot open configuration',str(e));return
        self.model=model;self.current=0;self.loading=True
        for key,var in self.boot_vars.items():var.set(model.boot[key])
        for key,var in self.theme_vars.items():var.set(model.theme[key])
        self.loading=False;self.dirty=False;self.title('Prism Boot Manager');self.refresh_list();self.load_entry()
        self.status.set(f'Editing {model.directory}')

    def close(self):
        if self.may_discard():self.destroy()

    def schedule_preview(self):
        if self.pending:self.after_cancel(self.pending)
        self.pending=self.after(60,self.preview)

    def preview(self):
        self.pending=None
        try:
            t=self.model.theme
            for key in COLORS:
                if len(t[key])!=7 or not t[key].startswith('#'):return
                int(t[key][1:],16)
            row_height=int(t['row_height']);radius=int(t['corner_radius']);dim=int(t['wallpaper_dim'])
            if not 64<=row_height<=112 or not 0<=radius<=32 or not 0<=dim<=100:return
            img=Image.new('RGB',(1280,800),t['background'])
            wallpaper=t['wallpaper']
            if wallpaper:
                path=self.model.asset_path(wallpaper)
                key=(str(path),path.stat().st_mtime_ns)
                if key!=self.wallpaper_key:
                    with Image.open(path) as source:self.wallpaper_cache=ImageOps.fit(source.convert('RGB'),(1280,800))
                    self.wallpaper_key=key
                img=Image.blend(self.wallpaper_cache,Image.new('RGB',(1280,800),'black'),dim/100)
            else:
                # A simple gradient approximation; actual firmware renders a radial glow.
                draw=ImageDraw.Draw(img)
                bg=tuple(int(t['background'][i:i+2],16) for i in (1,3,5));accent=tuple(int(t['accent'][i:i+2],16) for i in (1,3,5))
                for x in range(1280):
                    alpha=(x/1280)*.08
                    color=tuple(round(a*(1-alpha)+b*alpha) for a,b in zip(bg,accent))
                    draw.line((x,0,x,800),fill=color)
            draw=ImageDraw.Draw(img)
            def font(size):
                try:return ImageFont.truetype('/usr/share/fonts/TTF/Roboto-Regular.ttf',size)
                except OSError:return ImageFont.load_default(size=size)
            def txt(x,y,s,size,color,max_width=950):
                f=font(size)
                while s and draw.textlength(s,font=f)>max_width:s=s[:-1]
                draw.text((x,y),s,font=f,fill=color)
            draw.rounded_rectangle((106,40,138,72),radius=9,fill=t['accent']);txt(114,42,'P',22,t['background'])
            txt(152,45,'PRISM BOOT MANAGER',16,t['foreground']);txt(1052,45,'UEFI / x86_64',16,t['muted'])
            txt(106,152,self.model.boot['title'],38,t['foreground']);txt(106,210,'Choose an entry to continue.',16,t['muted'])
            visible=max(1,(800-108-260)//(row_height+12));first=max(0,self.current-visible+1)
            for i,e in enumerate(self.model.entries[first:first+visible],first):
                y=260+(i-first)*(row_height+12);active=i==self.current
                draw.rounded_rectangle((106,y,874,y+row_height),radius=radius,fill=t['surface'],outline=t['accent'] if active else t['surface'],width=2)
                draw.rounded_rectangle((124,y+(row_height-38)//2,162,y+(row_height+38)//2),radius=10,fill=t['accent'] if active else '#2D3A50')
                txt(135,y+(row_height-28)//2,str(i+1),16,t['background'] if active else t['muted'])
                ty=y+(row_height-53)//2
                txt(178,ty,e.title,22,t['foreground'],632);txt(178,ty+30,e.subtitle,16,t['muted'],632)
                if active:txt(837,y+(row_height-28)//2,'>',22,t['accent'])
            txt(918,272,'MAKE IT YOURS',16,t['accent']);txt(918,308,'Your machine.',22,t['foreground']);txt(918,338,'Your choice.',22,t['foreground']);txt(918,389,'Configured with plain text.',16,t['muted'])
            txt(106,728,'Up / Down  Choose     Enter  Boot     Esc  Cancel timer',16,t['muted'])
            if int(self.model.boot['timeout']):txt(106,693,f'Automatic boot in {self.model.boot["timeout"]} seconds. Any key cancels.',16,t['accent'])
            cw=max(1,self.canvas.winfo_width());ch=max(1,self.canvas.winfo_height())
            img.thumbnail((cw-4 if cw>4 else 1,ch-4 if ch>4 else 1),Image.Resampling.LANCZOS)
            self.preview_image=ImageTk.PhotoImage(img)
            self.canvas.delete('all');self.canvas.create_image(cw//2,ch//2,image=self.preview_image,anchor='center')
        except (ValueError,OSError):pass

def main():
    p=argparse.ArgumentParser(description='Prism Boot Manager settings')
    p.add_argument('--config-dir',type=Path,default=ROOT/'config');args=p.parse_args()
    try:app=App(args.config_dir)
    except Exception as e:
        print(f'Cannot open Prism Boot Manager: {e}',file=sys.stderr);return 1
    app.mainloop();return 0

if __name__=='__main__':raise SystemExit(main())
