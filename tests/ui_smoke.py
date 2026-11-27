"""Exercise editor actions and render both tabs on a virtual display."""
from pathlib import Path
import shutil
import sys
import tempfile
from PIL import Image, ImageGrab
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from settings.app import App
from settings.model import Configuration

with tempfile.TemporaryDirectory() as tmp:
    config=Path(tmp)/'config';shutil.copytree(ROOT/'config',config)
    app=App(config);app.update();app.preview();app.update()
    ImageGrab.grab().crop((0,0,1240,850)).save(ROOT/'build/settings-preview.png')
    app.add();app.entry_vars['id'].set('test_linux');app.entry_vars['title'].set('Test Linux')
    app.entry_vars['path'].set('/EFI/Linux/test.efi');app.boot_vars['default'].set('test_linux')
    app.boot_vars['timeout'].set('9');app.move(-1)
    assert app.model.entries[app.current].id=='test_linux'
    app.theme_vars['accent'].set('#A6E3A1')
    wallpaper=Path(tmp)/'image.png';Image.new('RGB',(300,180),(18,36,70)).save(wallpaper)
    app.model.import_wallpaper(wallpaper);app.theme_vars['wallpaper'].set(app.model.theme['wallpaper'])
    assert app.save()
    reloaded=Configuration.load(config)
    assert reloaded.boot['default']=='test_linux' and reloaded.boot['timeout']=='9'
    assert reloaded.entries[2].id=='test_linux' and reloaded.theme['accent']=='#A6E3A1'
    app.tabs.select(1);app.update();app.preview();app.update()
    ImageGrab.grab().crop((0,0,1240,850)).save(ROOT/'build/settings-theme-preview.png')
    app.remove();assert app.boot_vars['default'].get()!='test_linux'
    assert app.save();assert len(Configuration.load(config).entries)==3
    app.destroy()
print('PASS: desktop add, edit, reorder, default, timeout, wallpaper, save/reload and remove')
