"""Decode bounded raster uploads, reject bombs, and strip user metadata."""
import io
import warnings

from PIL import Image, ImageOps, UnidentifiedImageError

from .security import fail


def normalize_image(value):
    if not 12 <= len(value) <= 4 * 1024 * 1024:
        fail('Image must be smaller than 4 MiB', 413)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error', Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(value), formats=['PNG','JPEG','WEBP']) as image:
                width, height = image.size
                if not 1 <= width <= 8192 or not 1 <= height <= 8192 or width * height > 16_000_000:
                    fail('Image dimensions exceed 8192 per side or 16 megapixels', 413)
                if getattr(image, 'n_frames', 1) != 1:
                    fail('Animated images are not supported for representative thumbnails', 415)
                image.verify()
            with Image.open(io.BytesIO(value), formats=['PNG','JPEG','WEBP']) as image:
                image.load()
                image = ImageOps.exif_transpose(image)
                image = image.convert('RGBA' if 'A' in image.getbands() else 'RGB')
                # Fresh canvas strips EXIF, text, ICC and other embedded user metadata.
                clean = Image.new(image.mode, image.size)
                clean.paste(image)
                output = io.BytesIO()
                clean.save(output, format='PNG', optimize=True)
                normalized = output.getvalue()
                if len(normalized) > 8 * 1024 * 1024:
                    fail('Normalized thumbnail exceeds 8 MiB', 413)
                return normalized, clean.width, clean.height
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombWarning, Image.DecompressionBombError):
        fail('Uploaded content is not a valid bounded PNG/JPEG/WebP image', 415)
