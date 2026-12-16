import io
import uuid
from PIL import Image, ImageOps

MAX_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 16_000_000

def sanitize_image(upload, size):
    """Accept real JPEG/PNG only; cap size/pixels, strip metadata by re-encoding."""
    if size > MAX_BYTES:
        raise ValueError('Each image must be at most 5 MB.')
    try:
        upload.seek(0)
        with Image.open(upload) as image:
            if image.format not in ('JPEG', 'PNG') or image.width * image.height > MAX_PIXELS:
                raise ValueError('Use JPEG or PNG images, at most 16 megapixels.')
            image.load()
            output = io.BytesIO()
            # Reconstruct pixels to avoid retaining metadata.
            pixels = ImageOps.exif_transpose(image).convert('RGB')
            clean = Image.new('RGB', pixels.size)
            clean.paste(pixels)
            clean.save(output, format='JPEG', quality=85)
        if output.tell() > MAX_BYTES:
            raise ValueError('Processed image exceeds 5 MB.')
        return output.getvalue()
    except (OSError, SyntaxError, Image.DecompressionBombError) as exc:
        raise ValueError('Invalid or unsafe image.') from exc


def clean_image(upload):
    from django.core.files.base import ContentFile
    return ContentFile(sanitize_image(upload, upload.size), name=f'{uuid.uuid4().hex}.jpg')
