import configparser
from pathlib import Path
import shutil
import tempfile
import unittest
from PIL import Image
from settings.model import Configuration, Entry, ROOT

class ModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.directory=Path(self.tmp.name)/'config';shutil.copytree(ROOT/'config',self.directory)
        self.model=Configuration.load(self.directory)

    def test_roundtrip_and_backup(self):
        original=(self.directory/'boot.ini').read_bytes()
        self.model.entries.insert(0,Entry('linux','Linux','A unified kernel image','/EFI/Linux/arch.efi','quiet root=UUID=test'))
        self.model.boot['default']='linux';self.model.boot['timeout']='8'
        self.model.theme['accent']='#BBCCDD';self.model.save()
        loaded=Configuration.load(self.directory)
        self.assertEqual(loaded.entries[0].options,'quiet root=UUID=test')
        self.assertEqual(loaded.boot['default'],'linux');self.assertEqual(loaded.theme['accent'],'#BBCCDD')
        self.assertEqual((self.directory/'boot.ini.bak').read_bytes(),original)

    def test_reject_invalid_config_without_writing(self):
        original=(self.directory/'boot.ini').read_bytes()
        for value in ('-1','301','1.5','nan','99999999999999999999999'):
            self.model.boot['timeout']=value
            with self.assertRaises(ValueError):self.model.save()
        self.assertEqual((self.directory/'boot.ini').read_bytes(),original)

    def test_duplicate_and_missing_default(self):
        self.model.entries.append(self.model.entries[0])
        with self.assertRaises(ValueError):self.model.validate()
        self.model.entries.pop();self.model.boot['default']='missing'
        with self.assertRaises(ValueError):self.model.validate()

    def test_paths_cannot_escape(self):
        for path in ('/EFI/BootManager/../boot.ini','/etc/passwd','relative','/EFI/BootManager//test.bmp'):
            with self.assertRaises(ValueError):self.model.asset_path(path)
        (self.directory/'link').symlink_to('/tmp',target_is_directory=True)
        with self.assertRaises(ValueError):self.model.asset_path('/EFI/BootManager/link/test')

    def test_strict_syntax(self):
        for raw in ('[DEFAULT]\nx=y\n','[boot]\ntimeout: 5\n','[boot]\ntitle=Title\nmore text\n',
                    '[boot]\ntimeout=1\ntimeout=2\n','[boot]\ntitle=Caf\u00e9\n'):
            (self.directory/'boot.ini').write_text(raw)
            with self.assertRaises((ValueError,configparser.Error)):Configuration.load(self.directory)

    def test_wallpaper_conversion_and_export(self):
        source=Path(self.tmp.name)/'wallpaper.png';Image.new('RGBA',(2048,1200),(20,80,120,128)).save(source)
        self.model.import_wallpaper(source)
        file=self.model.asset_path(self.model.theme['wallpaper'])
        with Image.open(file) as img:
            self.assertEqual(img.format,'BMP');self.assertEqual(img.mode,'RGB');self.assertLessEqual(img.width,1920)
        destination=Path(self.tmp.name)/'export';self.model.export(destination)
        self.assertTrue((destination/'EFI/BOOT/BOOTX64.EFI').is_file())
        loaded=Configuration.load(destination/'EFI/BootManager')
        self.assertTrue(loaded.asset_path(loaded.theme['wallpaper']).is_file())
        with self.assertRaises(ValueError):self.model.export(destination)

    def test_bad_theme_does_not_overwrite_boot(self):
        self.model.boot['theme']='/EFI/BootManager/boot.ini'
        with self.assertRaises(ValueError):self.model.save()

    def test_unknown_fields_not_silently_removed(self):
        with (self.directory/'theme.ini').open('a') as f:f.write('\nnot_supported=yes\n')
        with self.assertRaises(ValueError):Configuration.load(self.directory)

if __name__=='__main__':unittest.main()
