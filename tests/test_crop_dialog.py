"""Check the actual Tk crop window when a graphical display is available."""
from pathlib import Path
import tempfile
from types import SimpleNamespace
import tkinter as tk
import unittest
from PIL import Image, ImageDraw
from gui_fpga import App, CropDialog


class CropDialogTests(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError as error:
            self.skipTest(f'Graphical display unavailable: {error}')
        self.directory = tempfile.TemporaryDirectory()
        path = Path(self.directory.name)/'digit.png'
        image = Image.new('RGB', (400, 600), 'white')
        ImageDraw.Draw(image).line((180, 220, 200, 380), fill=(25, 15, 70), width=8)
        image.save(path)
        self.app = App(self.root, image_path=path)
        self.root.update()

    def tearDown(self):
        self.app.close()
        self.directory.cleanup()

    def test_dialog_maps_before_grabbing_and_applies_source_coordinates(self):
        dialog = CropDialog(self.root, self.app.source, None, self.app.set_crop)
        self.assertTrue(dialog.window.winfo_viewable())
        self.assertEqual(dialog.window.grab_current(), dialog.window)
        ox, oy = dialog.offset
        scale = dialog.scale
        dialog.begin(SimpleNamespace(x=ox+300*scale, y=oy+450*scale))
        dialog.drag(SimpleNamespace(x=ox+100*scale, y=oy+150*scale))
        dialog.apply()
        self.root.update()
        self.assertEqual(self.app.crop_box, (100, 150, 300, 450))
        self.assertEqual(self.app.preprocess_info['crop_box'], [100, 150, 300, 450])
        self.assertEqual(self.app.image.size, (28, 28))
