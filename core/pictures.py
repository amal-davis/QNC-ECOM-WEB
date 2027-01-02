"""Checking an uploaded picture and making the sizes that pages show (DATA_MODEL.md section 4,
"ProductImage"). Nothing here knows about products, models or storage.

read() checks a picture from its content, never its name or the type a browser gives. square()
and encode() make clean copies: upright, in sRGB, and without anything hidden in the file, such
as the place and time that phones write into photos.
"""

import io
from dataclasses import dataclass

from django.core.exceptions import ValidationError
from PIL import Image, ImageCms, ImageOps, UnidentifiedImageError

MAX_BYTES = 15 * 1024 * 1024
# Larger pictures need too much memory to open: 8000 x 8000 takes about 200 MB.
MAX_SIDE = 8000
MIN_SIDE = 1200  # smaller is refused
GOOD_SIDE = 2000  # smaller gets a warning
SQUARE_WITHIN = 0.01
FORMATS = ("JPEG", "PNG", "WEBP")
MODES = ("RGB", "RGBA", "L", "LA", "P", "CMYK", "1")
# What HEIC and HEIF files say after "ftyp" in their first bytes.
HEIC_BRANDS = (b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1")


@dataclass(frozen=True)
class Checked:
    """A picture that can be used. width and height are as it is seen, upright."""

    width: int
    height: int

    @property
    def warning(self) -> str:
        return small_warning(min(self.width, self.height))


def small_warning(side: int) -> str:
    if side >= GOOD_SIDE:
        return ""
    return (
        f"The picture is {side} pixels wide. It can be used, but the zoom will be smaller. "
        f"{GOOD_SIDE} x {GOOD_SIDE} or more is best."
    )


def refuse_size(size: int):
    raise ValidationError(
        f"The file is {size / 1024**2:.1f} MB. The most is {MAX_BYTES // 1024**2} MB."
    )


def read(data: bytes) -> tuple[Checked, Image.Image]:
    """Check a picture's content and open it, upright. Raises ValidationError with one message
    that says what is wrong and what to do."""
    if len(data) > MAX_BYTES:
        refuse_size(len(data))
    if data[4:8] == b"ftyp" and data[8:12] in HEIC_BRANDS:
        raise ValidationError(
            "This is an iPhone photo (HEIC), which most browsers can't show. Save it as JPG and "
            "upload that. To take JPG photos: Settings, Camera, Formats, Most Compatible."
        )
    try:
        # Only these three readers ever run, whatever the file claims to be.
        picture = Image.open(io.BytesIO(data), formats=FORMATS)
        if max(picture.size) > MAX_SIDE:
            raise ValidationError(
                f"The picture is {picture.width} x {picture.height} pixels. The longest side can "
                f"be {MAX_SIDE}. Make it smaller first."
            )
        if getattr(picture, "n_frames", 1) > 1 and picture.format != "JPEG":
            raise ValidationError("This is a moving picture. Upload a still one.")
        picture.load()  # finds a file that was cut short
        picture = ImageOps.exif_transpose(picture)
    except UnidentifiedImageError:
        raise ValidationError("Upload a JPG, PNG or WebP picture.") from None
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError("The picture is damaged and can't be read. Save it again.") from None
    if picture.mode not in MODES:
        raise ValidationError("Save the picture as an ordinary JPG, then upload that.")

    width, height = picture.size
    if abs(width - height) > SQUARE_WITHIN * max(width, height):
        raise ValidationError(
            f"The picture is {width} x {height} pixels. It must be square. Crop it first."
        )
    if min(width, height) < MIN_SIDE:
        raise ValidationError(
            f"The picture is {width} x {height} pixels. It must be at least {MIN_SIDE} x "
            f"{MIN_SIDE}, and {GOOD_SIDE} x {GOOD_SIDE} or more is best."
        )
    return Checked(width, height), picture


def square(picture: Image.Image) -> Image.Image:
    """An exactly square copy in sRGB, with white behind clear parts and nothing hidden in it."""
    profile = picture.info.get("icc_profile")
    if profile and picture.mode in ("RGB", "CMYK"):
        try:
            picture = ImageCms.profileToProfile(
                picture, io.BytesIO(profile), ImageCms.createProfile("sRGB"), outputMode="RGB"
            )
        except ImageCms.PyCMSError:
            pass  # A broken profile: the colours are used as they are.
    side = min(picture.size)
    left, top = (picture.width - side) // 2, (picture.height - side) // 2
    picture = picture.crop((left, top, left + side, top + side))
    clean = Image.new("RGB", picture.size, "white")
    if picture.mode in ("RGBA", "LA", "P"):
        picture = picture.convert("RGBA")
        clean.paste(picture, mask=picture.getchannel("A"))
    else:
        clean.paste(picture.convert("RGB"))
    return clean


QUALITIES = {
    "avif": (62, 54, 46, 38),
    "webp": (80, 72, 64, 54),
    "jpg": (84, 76, 68, 60),
}
OPTIONS = {
    "avif": ("AVIF", {"speed": 6}),
    "webp": ("WEBP", {"method": 5}),
    "jpg": ("JPEG", {"progressive": True, "optimize": True}),
}


def encode(picture: Image.Image, width: int, extension: str, limit_kb: int) -> bytes:
    """A square picture at this width, as good as fits in limit_kb. The last try is kept
    whatever its size, so a very detailed picture still gets its file."""
    kind, options = OPTIONS[extension]
    small = picture.resize((width, width), Image.Resampling.LANCZOS)
    for quality in QUALITIES[extension]:
        out = io.BytesIO()
        small.save(out, kind, quality=quality, **options)
        if out.tell() <= limit_kb * 1000:
            break
    return out.getvalue()
