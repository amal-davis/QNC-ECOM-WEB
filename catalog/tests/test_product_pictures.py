"""S2 milestone 2: product photos (DATA_MODEL.md section 4, "ProductImage")."""

import io
from decimal import Decimal
from unittest import mock

import pytest
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.storage import FileSystemStorage, storages
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from PIL import Image, ImageChops, ImageCms

from catalog import product_pictures
from catalog.models import Category, Product, ProductImage, ProductVariant
from config.celery import app
from core import pictures
from core.storage import PrivateFileSystemStorage, PublicS3Storage

PLACE = b"SECRET-PLACE"


def photo(width=1200, height=None, kind="JPEG", mode="RGB", **options):
    """A soft, colourful picture, as bytes."""
    size = (width, height or width)
    across = Image.linear_gradient("L").rotate(90).resize(size)
    down = Image.linear_gradient("L").resize(size)
    made = Image.merge("RGB", (across, down, ImageChops.invert(across))).convert(mode)
    out = io.BytesIO()
    made.save(out, kind, **options)
    return out.getvalue()


@pytest.fixture(scope="module")
def good():
    return photo()


def problem(data):
    with pytest.raises(ValidationError) as found:
        pictures.read(data)
    return " ".join(found.value.messages)


# ---------- What is accepted ----------


@pytest.mark.parametrize("kind", ["JPEG", "PNG", "WEBP"])
def test_jpg_png_and_webp_are_accepted(kind):
    checked, picture = pictures.read(photo(1200, kind=kind))
    assert (checked.width, checked.height, picture.size) == (1200, 1200, (1200, 1200))


@pytest.mark.parametrize(
    ("side", "accepted", "warned"),
    [(1199, False, None), (1200, True, True), (1999, True, True), (2000, True, False)],
)
def test_the_smallest_sides(side, accepted, warned):
    data = photo(side)
    if not accepted:
        assert "at least 1200 x 1200" in problem(data) and "1199 x 1199" in problem(data)
        return
    warning = pictures.read(data)[0].warning
    assert bool(warning) is warned
    if warned:
        assert f"{side} pixels" in warning and "zoom will be smaller" in warning


@pytest.mark.parametrize(
    ("size", "fits"), [((1500, 1485), True), ((1485, 1500), True), ((1500, 1484), False)]
)
def test_square_within_one_percent(size, fits):
    if fits:
        picture = pictures.read(photo(*size))[1]
        assert pictures.square(picture).size == (1485, 1485)
    else:
        assert "must be square" in problem(photo(*size))


def test_a_sideways_phone_photo_is_measured_and_shown_upright():
    exif = Image.Exif()
    exif[0x0112] = 6  # turn a quarter to the right
    checked, picture = pictures.read(photo(1210, 1200, exif=exif))
    assert (checked.width, checked.height) == (1200, 1210) == picture.size
    plain = pictures.read(photo(1210, 1200))[1]
    assert picture.getpixel((10, 10)) != plain.getpixel((10, 10))


def heic(brand=b"heic"):
    return b"\x00\x00\x00\x18ftyp" + brand + b"\x00" * 2000


@pytest.mark.parametrize("brand", [b"heic", b"heix", b"mif1"])
def test_heic_is_refused_with_what_to_do(brand):
    message = problem(heic(brand))
    assert "iPhone photo (HEIC)" in message and "Save it as JPG" in message


def test_other_files_are_refused(good):
    for data in (b"", b"%PDF-1.7", b"<svg xmlns='http://www.w3.org/2000/svg'/>", b"GIF89a" * 9):
        assert problem(data) == "Upload a JPG, PNG or WebP picture."
    assert problem(photo(1200, kind="BMP")) == "Upload a JPG, PNG or WebP picture."
    assert problem(photo(1200, kind="GIF")) == "Upload a JPG, PNG or WebP picture."
    assert "damaged" in problem(good[: len(good) // 2])


def test_moving_pictures_are_refused():
    first, second = Image.new("RGB", (1200, 1200), "red"), Image.new("RGB", (1200, 1200), "blue")
    out = io.BytesIO()
    first.save(out, "WEBP", save_all=True, append_images=[second])
    assert "moving picture" in problem(out.getvalue())


def test_files_over_15_mb_are_refused(good):
    at_limit = good + b"\0" * (pictures.MAX_BYTES - len(good))
    assert pictures.read(at_limit)[0].width == 1200
    assert problem(at_limit + b"\0" * 1024**2) == "The file is 16.0 MB. The most is 15 MB."


def test_huge_pictures_are_refused_before_they_are_opened():
    data = io.BytesIO()
    Image.new("1", (8001, 8001)).save(data, "PNG")
    with mock.patch.object(Image.Image, "load", side_effect=AssertionError("it was opened")):
        assert "longest side can be 8000" in problem(data.getvalue())


# ---------- What is made ----------


def test_colours_and_clear_parts():
    clear = Image.new("RGBA", (1200, 1200), (0, 0, 0, 0))
    clear.paste((200, 30, 30, 255), (300, 300, 900, 900))
    made = pictures.square(clear)
    assert made.getpixel((5, 5)) == (255, 255, 255) and made.getpixel((600, 600)) == (200, 30, 30)
    # Print colours (CMYK) and greys become ordinary ones.
    for mode in ("CMYK", "L"):
        assert pictures.square(pictures.read(photo(1200, mode=mode))[1]).mode == "RGB"


def test_nothing_hidden_is_left_in_any_file():
    exif = Image.Exif()
    exif[0x010E] = PLACE.decode()
    exif.get_ifd(0x8825)[1] = "N"  # the place: latitude
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    xmp = b"<x:xmpmeta xmlns:x='adobe:ns:meta/'>" + PLACE + b"</x:xmpmeta>"
    data = photo(1200, exif=exif, icc_profile=profile, xmp=xmp, comment=PLACE)
    assert data.count(PLACE) == 3
    clean = pictures.square(pictures.read(data)[1])
    for extension in ("avif", "webp", "jpg"):
        made = pictures.encode(clean, 400, extension, 100)
        assert PLACE not in made
        info = Image.open(io.BytesIO(made))
        assert not dict(info.getexif()) and "xmp" not in info.info, extension
        assert not {"icc_profile", "comment"} & set(info.info), extension


def test_the_quality_goes_down_to_fit_the_limit():
    noise = Image.effect_noise((1200, 1200), 90).convert("RGB")
    best, smaller = (len(pictures.encode(noise, 400, "webp", kb)) for kb in (10_000, 1))
    assert smaller < best


# ---------- Saving, with the sizes made in the task ----------


@pytest.fixture
def product(db):
    steel, _ = Category.objects.get_or_create(path="steel", defaults={"slug": "steel"})
    lockers = Category.objects.create(parent=steel, name="Lockers", slug="lockers")
    return Product.objects.create(sku="QN-1", name="A locker", slug="a-locker", category=lockers)


@pytest.fixture(autouse=True)
def folders(tmp_path, settings, monkeypatch):
    """Files go to this test's own folders, never to the project's."""
    settings.MEDIA_ROOT = tmp_path / "public"
    private = PrivateFileSystemStorage(location=tmp_path / "private")
    monkeypatch.setattr(ProductImage._meta.get_field("original"), "storage", private)
    return tmp_path


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    return lambda: django_capture_on_commit_callbacks(execute=True)


def files(folder, part):
    root = folder / part
    return sorted(p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file())


def add(product, data, name="photo.jpg", **values):
    return ProductImage.objects.create(product=product, original=ContentFile(data, name), **values)


def test_every_size_is_made_and_the_original_is_private(product, folders, commit):
    with commit():
        image = add(product, photo(2100))
        assert image.status == "waiting" and not image.is_ready and image.picture() is None
        assert not ProductImage.objects.ready().exists()
    image.refresh_from_db()
    assert (image.status, image.widths, image.width, image.warning) == (
        "ready", [400, 800, 1200, 2000], 2100, "",
    )  # fmt: skip
    assert list(product.images.ready()) == [image]
    folder = f"products/{image.sizes_key}"
    wanted = [f"{folder}/{w}.{kind}" for w in image.widths for kind in ("avif", "webp")]
    assert files(folders, "public") == sorted([*wanted, f"{folder}/1200.jpg"])
    assert files(folders, "private") == ["products/originals/photo.jpg"]
    for name in files(folders, "public"):
        width, kind = name.rsplit("/", 1)[1].split(".")
        path = folders / "public" / name
        with Image.open(path) as made:
            assert made.size == (int(width), int(width))
            assert made.format == {"avif": "AVIF", "webp": "WEBP", "jpg": "JPEG"}[kind]
        limit = product_pictures.SIZES[int(width)]
        assert path.stat().st_size <= 1000 * {"avif": limit, "webp": limit * 1.3, "jpg": 280}[kind]


def test_a_smaller_picture_is_never_enlarged(product, good, commit):
    with commit():
        image = add(product, good)
    image.refresh_from_db()
    assert image.widths == [400, 800, 1200] and "1200 pixels" in image.warning
    shown = image.picture("A locker")
    base = f"/media/products/{image.sizes_key}"
    assert shown == {
        "url": f"{base}/1200.webp",
        "srcset": f"{base}/400.webp 400w, {base}/800.webp 800w, {base}/1200.webp 1200w",
        "avif": f"{base}/400.avif 400w, {base}/800.avif 800w, {base}/1200.avif 1200w",
        "preview": f"{base}/1200.jpg",
        "zoom": {"url": f"{base}/1200.webp", "width": 1200, "height": 1200},
        "width": 1200,
        "height": 1200,
        "alt": "A locker",
    }
    image.alt_text = "The open door"
    assert image.picture("A locker")["alt"] == "The open door"


def test_bad_pictures_are_never_saved(product, good, folders):
    for data, message in ((heic(), "HEIC"), (photo(1000), "at least 1200"), (b"x", "Upload a")):
        image = ProductImage(product=product, original=SimpleUploadedFile("a.jpg", data))
        with pytest.raises(ValidationError) as found:
            image.full_clean()  # as in the admin
        assert list(found.value.message_dict) == ["original"]
        assert message in str(found.value)
        with pytest.raises(ValidationError, match=message):
            image.save()  # as in any other code
    big = ProductImage(
        product=product, original=ContentFile(good + b"\0" * pictures.MAX_BYTES, "a.jpg")
    )
    with pytest.raises(ValidationError, match=r"The most is 15 MB"):
        big.save()
    assert not ProductImage.objects.exists() and files(folders, "private") == []


def test_a_replaced_picture_gets_new_names_and_the_old_stays_until_then(
    product, good, folders, commit, monkeypatch
):
    with commit():
        image = add(product, good)
    image.refresh_from_db()
    old_key, old_files = image.sizes_key, files(folders, "public")

    started = []
    real_start = product_pictures.start
    monkeypatch.setattr(product_pictures, "start", started.append)
    with commit():
        image.original = ContentFile(photo(1300), "new.jpg")
        image.save()
    image.refresh_from_db()
    assert started == [image.pk] and image.status == "waiting"
    assert image.is_ready and image.sizes_key == old_key  # still on the website
    assert files(folders, "public") == old_files
    assert files(folders, "private") == ["products/originals/new.jpg"]

    with commit():
        real_start(image.pk)
    image.refresh_from_db()
    assert image.status == "ready" and image.sizes_key != old_key
    assert len(files(folders, "public")) == 7
    assert all(image.sizes_key in name for name in files(folders, "public"))


def test_other_changes_do_not_make_the_sizes_again(product, good, commit, monkeypatch):
    with commit():
        image = add(product, good)
    image.refresh_from_db()
    monkeypatch.setattr(product_pictures, "start", mock.Mock(side_effect=AssertionError))
    monkeypatch.setattr(pictures, "read", mock.Mock(side_effect=AssertionError))
    with commit():
        image.alt_text = "New words"
        image.full_clean()
        image.save()
        image.save(update_fields=["sort_order"])
    image.refresh_from_db()
    assert image.is_ready and image.alt_text == "New words"


def test_making_twice_leaves_the_same_files(product, good, folders, commit):
    with commit():
        image = add(product, good)
    before = files(folders, "public")
    with commit():
        assert product_pictures.make(image.pk) is True
    assert files(folders, "public") == before


def test_deleting_removes_the_files(product, good, folders, commit):
    with commit():
        add(product, good)
        add(product, good)  # the same photo twice: each has its own files
    assert len(files(folders, "public")) == 14
    with commit():
        product.images.first().delete()
    assert len(files(folders, "public")) == 7 and len(files(folders, "private")) == 1
    with commit():
        product.delete()
    assert files(folders, "public") == files(folders, "private") == []


@pytest.mark.parametrize("change", ["deleted", "replaced"])
def test_a_picture_changed_while_its_sizes_are_made(product, good, folders, commit, change):
    image = add(product, good)
    real = pictures.square

    def change_it(picture):
        if change == "deleted":
            ProductImage.objects.filter(pk=image.pk).delete()
        else:
            ProductImage.objects.filter(pk=image.pk).update(sha256="0" * 64)
        return real(picture)

    with mock.patch.object(pictures, "square", change_it), commit():
        assert product_pictures.make(image.pk) is False
    assert files(folders, "public") == []
    assert product_pictures.make(image.pk + 99) is False


def test_a_rolled_back_save_starts_nothing(product, good, commit, monkeypatch):
    from django.db import transaction

    start = mock.Mock()
    monkeypatch.setattr(product_pictures, "start", start)
    with commit():
        with pytest.raises(RuntimeError), transaction.atomic():
            add(product, good)
            raise RuntimeError("something else failed")
    start.assert_not_called()


# ---------- The task ----------


class Flaky(FileSystemStorage):
    """Fails the first `failures` saves."""

    failures = 0

    def _save(self, name, content):
        if Flaky.failures:
            Flaky.failures -= 1
            raise ConnectionError("the bucket does not answer")
        return super()._save(name, content)


@pytest.mark.parametrize(("failures", "status"), [(3, "ready"), (4, "failed")])
def test_the_task_tries_again_three_times(
    product, good, folders, commit, monkeypatch, failures, status
):
    # Run the retries, as a worker does; the test settings raise them instead.
    monkeypatch.setitem(app.conf, "task_eager_propagates", False)
    Flaky.failures = failures
    monkeypatch.setitem(storages._storages, "default", Flaky(folders / "public"))
    with commit():
        image = add(product, good)
    Flaky.failures = 0
    image.refresh_from_db()
    assert image.status == status
    if status == "failed":
        assert image.problem and not image.is_ready
        assert not product.images.ready().exists()
        # The command repairs it.
        with commit():
            call_command("make_picture_sizes", stdout=(out := io.StringIO()))
        image.refresh_from_db()
        assert out.getvalue().strip() == "1 made, 0 failed."
        assert image.status == "ready" and image.problem == ""


def test_the_command_says_what_failed(product, good, commit, folders):
    with commit():
        image, other = add(product, good), add(product, good, "b.jpg")
    (folders / "private" / image.original.name).unlink()
    call_command("make_picture_sizes", stdout=(out := io.StringIO()))
    assert out.getvalue().strip() == "0 made, 0 failed."  # nothing is waiting
    with pytest.raises(CommandError, match=f"Picture {image.pk}: FileNotFoundError"):
        call_command("make_picture_sizes", "--all", stdout=(out := io.StringIO()))
    assert out.getvalue().strip() == "1 made, 1 failed."
    image.refresh_from_db()
    other.refresh_from_db()
    assert (image.status, other.status) == ("failed", "ready")
    assert image.is_ready  # its earlier sizes are still there


@pytest.mark.parametrize(
    ("debug", "broker", "inline"),
    [(True, False, True), (True, True, False), (False, False, False), (False, True, False)],
)
def test_sizes_are_made_at_once_only_in_development_without_a_broker(
    settings, monkeypatch, debug, broker, inline
):
    settings.DEBUG, settings.CELERY_TASK_ALWAYS_EAGER = debug, False
    make, delay = mock.Mock(), mock.Mock()
    monkeypatch.setattr(product_pictures, "broker_answers", lambda: broker)
    monkeypatch.setattr(product_pictures, "make", make)
    monkeypatch.setattr("catalog.tasks.make_picture_sizes.delay", delay)
    product_pictures.start(7)
    assert make.called is inline and delay.called is not inline


def test_eager_development_never_asks_the_broker(settings, monkeypatch):
    settings.DEBUG, settings.CELERY_TASK_ALWAYS_EAGER = True, True
    delay = mock.Mock()
    monkeypatch.setattr(product_pictures, "broker_answers", mock.Mock(side_effect=AssertionError))
    monkeypatch.setattr("catalog.tasks.make_picture_sizes.delay", delay)
    product_pictures.start(7)
    delay.assert_called_once_with(7)


def test_a_queue_that_is_down_never_stops_the_save(product, good, commit, monkeypatch):
    down = mock.Mock(side_effect=ConnectionError("no broker"))
    monkeypatch.setattr("catalog.tasks.make_picture_sizes.delay", down)
    with commit():
        image = add(product, good)
    image.refresh_from_db()
    assert down.called and image.status == "waiting"


def test_the_broker_check(settings):
    settings.CELERY_BROKER_URL = ""
    assert product_pictures.broker_answers() is False
    settings.CELERY_BROKER_URL = "redis://127.0.0.1:1/0"
    with mock.patch.object(app, "connection_for_write") as connect:
        connect.return_value.__enter__.return_value.ensure_connection.side_effect = OSError
        assert product_pictures.broker_answers() is False
        connect.return_value.__enter__.return_value.ensure_connection.side_effect = None
        assert product_pictures.broker_answers() is True


# ---------- Storage and tidiness ----------


def test_the_public_bucket_lets_browsers_keep_product_photos_for_a_year():
    storage = PublicS3Storage(bucket_name="public-bucket")
    for kind in ("avif", "webp", "jpg"):
        name = f"products/1-abc/400.{kind}"
        params = storage._get_write_parameters(name, ContentFile(b"x"))
        assert params["CacheControl"] == "public, max-age=31536000, immutable"
        assert params["ContentType"] == f"image/{'jpeg' if kind == 'jpg' else kind}"
    assert "CacheControl" not in storage._get_write_parameters("banners/a.jpg", ContentFile(b"x"))


def test_names_change_with_the_picture_and_the_recipe(monkeypatch):
    first = product_pictures.key_for(1, "a" * 64)
    assert first == product_pictures.key_for(1, "a" * 64)
    assert (
        len({first, product_pictures.key_for(2, "a" * 64), product_pictures.key_for(1, "b" * 64)})
        == 3
    )
    monkeypatch.setattr(product_pictures, "RECIPE", "2")
    assert product_pictures.key_for(1, "a" * 64) != first


def test_a_variant_photo_is_deleted_with_its_variant(product, good, commit, folders):
    variant = ProductVariant.objects.create(product=product, sku="QN-1-A", price=Decimal("10"))
    with commit():
        add(product, good, variant=variant)
    with commit():
        variant.delete()
    assert files(folders, "public") == []
