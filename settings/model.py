"""Config validation, atomic saves and EFI folder export. No root privileges needed."""
from __future__ import annotations
import configparser
from dataclasses import dataclass, field
import hashlib
import io
from pathlib import Path
import re
import shutil
import tempfile
import os

ROOT = Path(__file__).resolve().parents[1]
PREFIX = '/EFI/BootManager/'
COLORS = {'background': '#101521', 'surface': '#1C2535', 'foreground': '#F3F5FA',
          'muted': '#9BAAC0', 'accent': '#89B4FA'}
THEME_DEFAULTS = {**COLORS, 'wallpaper': '', 'wallpaper_dim': '45', 'corner_radius': '16', 'row_height': '82'}
BOOT_DEFAULTS = {'title': 'Where to next?', 'timeout': '0', 'theme': PREFIX + 'theme.ini'}
ENTRY_DEFAULTS = {'title': '', 'subtitle': '', 'path': '', 'options': '', 'action': 'efi'}

def text(value: str, cap: int, label: str, required=False):
    if (required and not value) or len(value) >= cap or any(ord(c)<32 or ord(c)>126 for c in value):
        raise ValueError(f'{label}: use {"1" if required else "0"}-{cap-1} printable ASCII characters.')
    if value != value.strip():
        raise ValueError(f'{label}: remove leading or trailing spaces.')

def identifier(value: str):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,31}', value):
        raise ValueError('Entry IDs need 1-31 letters, numbers, underscores or hyphens.')

def efi_path(value: str):
    text(value, 256, 'EFI path', True)
    path = value.replace('\\', '/')
    if not path.startswith('/') or any(p in ('', '.', '..') for p in path[1:].split('/')) or re.search(r'[:*?"<>|]', path):
        raise ValueError('Use an absolute EFI path, for example /EFI/Linux/arch.efi; no .. segments.')

def integer(value: str, lo: int, hi: int, label: str):
    if not re.fullmatch(r'[0-9]+', value) or not lo <= int(value) <= hi:
        raise ValueError(f'{label}: enter a whole number from {lo} to {hi}.')

def parser():
    p = configparser.ConfigParser(interpolation=None, delimiters=('=',), strict=True,
                                  empty_lines_in_values=False, inline_comment_prefixes=None)
    p.optionxform = str
    return p

def read_ini(path: Path):
    raw = path.read_bytes()
    if not raw or len(raw)>65536 or any(c>126 or (c<32 and c not in (9,10,13)) for c in raw):
        raise ValueError(f'{path.name}: expected ASCII text, at most 64 KiB.')
    # Match the firmware grammar: no multiline values, DEFAULT sections or ':' delimiters.
    for line in raw.decode('ascii').split('\n'):
        if len(line)>=1024:
            raise ValueError(f'{path.name}: line exceeds 1023 characters.')
        s=line.strip()
        if s and not s.startswith(('#',';')):
            if s.startswith('['):
                if not s.endswith(']') or s=='[DEFAULT]':
                    raise ValueError(f'{path.name}: invalid section.')
            elif '=' not in s:
                raise ValueError(f'{path.name}: expected key = value.')
    p=parser()
    # Removing indentation prevents ConfigParser treating a firmware key as continuation.
    p.read_string('\n'.join(line.strip() for line in raw.decode('ascii').split('\n')))
    if p.defaults(): raise ValueError('DEFAULT sections are unsupported.')
    return p

def check_keys(values, allowed, label):
    extra=set(values)-set(allowed)
    if extra: raise ValueError(f'{label}: unknown keys: {", ".join(sorted(extra))}')

@dataclass
class Entry:
    id: str
    title: str = ''
    subtitle: str = ''
    path: str = ''
    options: str = ''
    action: str = 'efi'

    def validate(self):
        identifier(self.id)
        text(self.title,64,'Entry title',True)
        text(self.subtitle,128,'Entry subtitle')
        text(self.options,512,'Load options')
        if self.action not in ('efi','reboot','shutdown'): raise ValueError('Unknown entry action.')
        if self.action=='efi': efi_path(self.path)
        elif self.path or self.options: raise ValueError('Restart and power-off entries must have empty path and options.')

@dataclass
class Configuration:
    directory: Path
    boot: dict = field(default_factory=lambda: dict(BOOT_DEFAULTS))
    theme: dict = field(default_factory=lambda: dict(THEME_DEFAULTS))
    entries: list[Entry] = field(default_factory=list)

    @classmethod
    def load(cls, directory):
        model=cls(Path(directory).resolve())
        p=read_ini(model.directory/'boot.ini')
        if 'boot' not in p: raise ValueError('Missing [boot] section.')
        check_keys(p['boot'], (*BOOT_DEFAULTS,'default'), 'boot.ini')
        model.boot.update(p['boot'])
        for section in p.sections():
            if section=='boot': continue
            if not section.startswith('entry:'): raise ValueError(f'Unknown section: {section}')
            check_keys(p[section], ENTRY_DEFAULTS, section)
            model.entries.append(Entry(section[6:], **dict(p[section])))
        if model.entries and 'default' not in model.boot: model.boot['default']=model.entries[0].id
        theme=read_ini(model.asset_path(model.boot['theme']))
        if theme.sections()!=['theme']: raise ValueError('Theme file must contain one [theme] section.')
        check_keys(theme['theme'], THEME_DEFAULTS, 'theme.ini')
        model.theme.update(theme['theme'])
        model.validate()
        return model

    def asset_path(self, path):
        efi_path(path)
        normalized=path.replace('\\','/')
        if not normalized.startswith(PREFIX):
            raise ValueError(f'The editor manages themes and wallpapers inside {PREFIX}.')
        target=(self.directory/normalized[len(PREFIX):]).resolve()
        if not target.is_relative_to(self.directory.resolve()): raise ValueError('Asset escapes the config directory.')
        return target

    def validate(self):
        check_keys(self.boot,(*BOOT_DEFAULTS,'default'),'boot.ini')
        check_keys(self.theme,THEME_DEFAULTS,'theme.ini')
        text(self.boot['title'],64,'Menu heading',True)
        integer(self.boot['timeout'],0,300,'Boot timeout')
        theme_path=self.asset_path(self.boot['theme'])
        if theme_path in (self.directory/'boot.ini',self.directory/'diagnostics.efi'):
            raise ValueError('Theme path conflicts with the boot config or an EFI program.')
        if not 1<=len(self.entries)<=32: raise ValueError('Add between 1 and 32 entries.')
        ids=[]
        for e in self.entries:
            e.validate()
            if e.id in ids: raise ValueError(f'Duplicate entry ID: {e.id}')
            ids.append(e.id)
        if self.boot.get('default') not in ids: raise ValueError('Choose a default entry that exists.')
        for key in COLORS:
            if not re.fullmatch(r'#[0-9A-Fa-f]{6}',self.theme[key]): raise ValueError(f'{key}: use #RRGGBB.')
        for key,lo,hi in [('wallpaper_dim',0,100),('corner_radius',0,32),('row_height',64,112)]:
            integer(self.theme[key],lo,hi,key.replace('_',' '))
        if self.theme['wallpaper']: self.asset_path(self.theme['wallpaper'])

    def serialize(self):
        self.validate()
        boot=parser(); boot['boot']=self.boot
        for e in self.entries:
            boot['entry:'+e.id]={key:getattr(e,key) for key in ENTRY_DEFAULTS}
        theme=parser(); theme['theme']=self.theme
        def render(p):
            s=io.StringIO(); p.write(s); return s.getvalue()
        return render(boot),render(theme)

    def save(self):
        boot,theme=self.serialize()
        targets=[(self.asset_path(self.boot['theme']),theme),(self.directory/'boot.ini',boot)]
        originals={p:p.read_bytes() if p.exists() else None for p,_ in targets}
        written=[]
        try:
            for path,content in targets:
                if originals[path] is not None:
                    shutil.copy2(path,path.with_name(path.name+'.bak'))
                atomic_write(path,content.encode('ascii'))
                written.append(path)
        except OSError:
            for path in reversed(written):
                if originals[path] is None: path.unlink(missing_ok=True)
                else: atomic_write(path,originals[path])
            raise

    def import_wallpaper(self, source):
        from PIL import Image, ImageOps
        with Image.open(source) as img:
            img=ImageOps.exif_transpose(img).convert('RGB')
            img.thumbnail((1920,1080),Image.Resampling.LANCZOS)
            data=io.BytesIO(); img.save(data,format='BMP'); raw=data.getvalue()
        name='wallpaper-'+hashlib.sha256(raw).hexdigest()[:12]+'.bmp'
        atomic_write(self.directory/name,raw)
        self.theme['wallpaper']=PREFIX+name

    def export(self, destination):
        """Create an EFI folder in a destination with no existing EFI folder."""
        boot,theme=self.serialize()
        destination=Path(destination).resolve()
        if (destination/'EFI').exists(): raise ValueError('Choose a folder without an existing EFI directory.')
        for name in ('BOOTX64.EFI','diagnostics.efi'):
            if not (ROOT/'build'/name).is_file(): raise ValueError('Build the EFI programs first: run make.')
        destination.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='.bootmanager-',dir=destination) as tmp:
            efi=Path(tmp)/'EFI'; manager=efi/'BootManager'
            (efi/'BOOT').mkdir(parents=True); manager.mkdir()
            shutil.copy2(ROOT/'build/BOOTX64.EFI',efi/'BOOT/BOOTX64.EFI')
            shutil.copy2(ROOT/'build/diagnostics.efi',manager/'diagnostics.efi')
            (manager/'boot.ini').write_text(boot,encoding='ascii')
            theme_relative=self.asset_path(self.boot['theme']).relative_to(self.directory)
            theme_destination=manager/theme_relative
            if theme_destination in (manager/'diagnostics.efi',): raise ValueError('Theme path conflicts with an EFI program.')
            theme_destination.parent.mkdir(parents=True,exist_ok=True)
            theme_destination.write_text(theme,encoding='ascii')
            if self.theme['wallpaper']:
                source=self.asset_path(self.theme['wallpaper'])
                target=manager/source.relative_to(self.directory)
                if target in (manager/'boot.ini',theme_destination,manager/'diagnostics.efi'):
                    raise ValueError('Wallpaper path conflicts with another file.')
                target.parent.mkdir(parents=True,exist_ok=True)
                shutil.copy2(source,target)
            shutil.copytree(ROOT/'licenses',manager/'licenses')
            efi.rename(destination/'EFI')

def atomic_write(path: Path, data: bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.'+path.name+'.',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            f.write(data); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        Path(tmp).unlink(missing_ok=True)
