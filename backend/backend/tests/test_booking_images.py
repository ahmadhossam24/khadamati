import io
import unittest
from PIL import Image
from apps.catalog.media import sanitize_image, MAX_BYTES

class ImageTests(unittest.TestCase):
    def image(self, kind='PNG'):
        f=io.BytesIO(); Image.new('RGB',(12,12),'green').save(f,format=kind); return f
    def test_reencodes_png_jpeg(self):
        for kind in ['PNG','JPEG']:
            with self.subTest(kind=kind):
                f=self.image(kind); out=sanitize_image(f,len(f.getvalue()))
                with Image.open(io.BytesIO(out)) as result:
                    self.assertEqual(result.format,'JPEG'); self.assertEqual(result.size,(12,12))
    def test_rejects_non_image(self):
        with self.assertRaises(ValueError): sanitize_image(io.BytesIO(b'<svg>not a photo</svg>'),22)
    def test_rejects_gif(self):
        f=self.image('GIF')
        with self.assertRaises(ValueError): sanitize_image(f,len(f.getvalue()))
    def test_rejects_large_input(self):
        with self.assertRaises(ValueError): sanitize_image(io.BytesIO(),MAX_BYTES+1)
    def test_rejects_large_dimensions(self):
        f=io.BytesIO(); Image.new('1',(4001,4001)).save(f,format='PNG')
        with self.assertRaises(ValueError): sanitize_image(f,len(f.getvalue()))
    def test_strips_exif(self):
        exif=Image.Exif(); exif[270]='private metadata'
        f=io.BytesIO(); Image.new('RGB',(12,12)).save(f,format='JPEG',exif=exif)
        out=sanitize_image(f,len(f.getvalue()))
        with Image.open(io.BytesIO(out)) as result: self.assertFalse(result.getexif())
