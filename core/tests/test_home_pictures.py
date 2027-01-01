"""The home page's picture slots (core/home_pictures.py) and the script that fills them
(scripts/home_pictures.py): the files match the manifest, samples never reach production, the
page stays light, and the pictures the user adds land where they should."""

import io
import json
import re
from pathlib import Path

import pytest
from django.conf import settings as django_settings
from PIL import Image

from core import home_pictures, launch
from core.home_pictures import SLOTS
from scripts import home_pictures as script

ROOT = Path(django_settings.BASE_DIR)


# ---------- What is in the repository ----------


def test_every_slot_has_its_files_and_nothing_else_is_kept():
    rows = json.loads(home_pictures.MANIFEST.read_text(encoding="utf-8"))
    assert list(rows) == [slot for slot in SLOTS if slot in rows]
    # Only a room's own 3D scene may be empty: its page shows the general one until then.
    assert all(SLOTS[slot].room for slot in SLOTS if slot not in rows)
    wanted = {"manifest.json", "CREDITS.md"}
    for slot, row in rows.items():
        assert row["source"] in ("qnc", "sample")
        assert set(row["crops"]) == set(script.crops_of(slot))
        for crop, made in row["crops"].items():
            shape = getattr(SLOTS[slot], crop).size
            assert made["width"] / made["height"] == pytest.approx(shape[0] / shape[1], abs=0.01)
            assert made["widths"] == sorted(set(made["widths"]))
            for width in made["widths"]:
                for extension, kind in (("avif", "AVIF"), ("webp", "WEBP")):
                    name = home_pictures.file_name(slot, crop, width, extension)
                    wanted.add(name)
                    with Image.open(home_pictures.DIRECTORY / name) as image:
                        assert (image.format, image.width) == (kind, width), name
                        assert not image.getexif(), name
    assert {path.name for path in home_pictures.DIRECTORY.iterdir()} == wanted


def test_the_page_stays_within_its_weight_limits():
    assert script.LIMIT_KB == {"phone": 700, "desktop": 900, "first": 120}
    for name, size in script.weight().items():
        assert 0 < size <= script.LIMIT_KB[name], name


def test_credits_are_kept_with_the_renders():
    credits = (home_pictures.DIRECTORY / "CREDITS.md").read_text(encoding="utf-8")
    assert "CC BY 4.0" in credits and "Wayfair, LLC and Darmstadt Graphics Group GmbH" in credits


@pytest.mark.parametrize("room", ["kitchen", "bedroom", "dining"])
def test_own_renders_have_their_credits(room):
    rows = home_pictures.manifest()
    for n in (1, 2, 3, 4):
        slot = f"3d-{room}-step-{n}"
        credit = rows[slot]["credit"]
        assert home_pictures.sample_source(slot) == "Own render, Softverses"
        assert credit["licence"].startswith("Own work")
        plant = (
            'the plant model "DiffuseTransmissionPlant", '
            "© 2024 Darmstadt Graphics Group GmbH, CC BY 4.0"
        )
        assert (plant in credit["licence"]) is (n == 4)


def test_credits_file_matches_the_manifest(tmp_path, monkeypatch):
    kept = (home_pictures.DIRECTORY / "CREDITS.md").read_text(encoding="utf-8")
    monkeypatch.setattr(script, "DIRECTORY", tmp_path)
    script.write_credits()
    assert (tmp_path / "CREDITS.md").read_text(encoding="utf-8") == kept
    for slot in home_pictures.manifest():
        assert f"\n| {slot} | " in kept


# ---------- Samples and QNC's own photos ----------


def set_rows(monkeypatch, **changes):
    rows = {slot: dict(row) for slot, row in home_pictures.manifest().items()}
    for slot, source in changes.items():
        rows[slot.replace("_", "-")]["source"] = source
    monkeypatch.setattr(home_pictures, "manifest", lambda: rows)


@pytest.mark.parametrize("shown", [True, False])
def test_samples_only_with_the_setting_and_real_photos_always(settings, monkeypatch, shown):
    settings.SHOW_SAMPLE_CONTENT = shown
    set_rows(monkeypatch, hero_shop="qnc", tile_kids="sample")
    real, sample = home_pictures.picture("hero-shop"), home_pictures.picture("tile-kids")
    assert real["sample"] is False
    assert (sample is not None) is shown
    if sample:
        assert sample["sample"] is True


def test_an_empty_slot_is_a_plain_block(monkeypatch):
    monkeypatch.setattr(home_pictures, "manifest", lambda: {})
    assert home_pictures.picture("hero-shop") is None
    assert home_pictures.is_real("hero-shop") is False


@pytest.mark.django_db
def test_a_real_photo_shows_on_production_with_no_tag(client, settings, monkeypatch):
    settings.SHOW_SAMPLE_CONTENT = False
    set_rows(monkeypatch, hero_shop="qnc", tile_kids="qnc")
    html = client.get("/").content.decode()
    assert "hero-shop-desktop-" in html and "tile-kids-desktop-" in html
    assert "hero-interiors-desktop-" not in html and "Sample picture" not in html
    # The path without a photo is a plain block beside it; the range tiles keep their shape.
    assert html.count("path--plain") == 1
    assert html.count("night-tiles--plain") == 1  # the rooms: none has a photo


def test_launch_check_lists_each_slot_until_it_has_a_real_photo(monkeypatch):
    listed = [what for page, what in launch.picture_slots() if page == "Home page"]
    waiting = [n for n, s in SLOTS.items() if s.needed and not home_pictures.is_real(n)]
    assert [re.search(r"\(([\w-]+)\)$", what).group(1) for what in listed] == waiting
    set_rows(monkeypatch, band_showroom="qnc")
    after = [what for page, what in launch.picture_slots() if page == "Home page"]
    assert not any("(band-showroom)" in what for what in after)


# ---------- The script ----------


@pytest.fixture
def folders(tmp_path, monkeypatch):
    """The script on folders of its own: the project's pictures are never touched."""
    inbox, out = tmp_path / "home-pictures", tmp_path / "out"
    inbox.mkdir()
    monkeypatch.setattr(script, "INBOX", inbox)
    monkeypatch.setattr(script, "DIRECTORY", out)
    monkeypatch.setattr(script, "MANIFEST", out / "manifest.json")
    return inbox, out


def rows_in(out):
    return json.loads((out / "manifest.json").read_text(encoding="utf-8"))


def test_inbox_file_names(folders):
    inbox, _ = folders
    for name in (
        "hero-shop.jpg",
        "Hero-Interiors-Phone.PNG",
        "tile-kids-phone.jpg",
        "sofa.jpg",
        "3d-step-1.pdf",
        "tile-sofas.jpg",
        "tile-sofas.png",
    ):
        (inbox / name).write_bytes(b"")
    found, problems = script.inbox(inbox)
    assert {slot: list(files) for slot, files in found.items()} == {
        "hero-shop": ["both"],
        "hero-interiors": ["phone"],
        "tile-sofas": ["both"],
    }
    text = "\n".join(problems)
    assert len(problems) == 4
    for part in (
        "sofa.jpg: no slot",
        "3d-step-1.pdf: not a picture",
        "one picture for all screens",
    ):
        assert part in text
    assert "tile-sofas.png: tile-sofas.jpg is for the same place" in text


@pytest.mark.parametrize(("arguments", "source"), [([], "sample"), (["--real"], "qnc")])
def test_a_new_picture_goes_in_as_a_sample_unless_it_is_real(folders, capsys, arguments, source):
    inbox, out = folders
    photo = Image.new("RGB", (700, 1200), "#806040")
    exif = Image.Exif()
    exif[0x010E] = "a customer's home"
    photo.save(inbox / "tile-kids.jpg", exif=exif)
    assert script.main(arguments) == 0
    row = rows_in(out)["tile-kids"]
    assert (row["source"], row["treated"]) == (source, False)
    # Never enlarged: the widths stop at the photo's own.
    assert row["crops"]["desktop"]["widths"] == [360, 540, 700]
    assert "SMALL" in capsys.readouterr().out
    files = sorted(path.name for path in out.iterdir())
    assert files == sorted(
        ["manifest.json", "CREDITS.md"]
        + [f"tile-kids-desktop-{w}.{e}" for w in (360, 540, 700) for e in ("avif", "webp")]
    )
    with Image.open(out / "tile-kids-desktop-360.webp") as image:
        assert not image.getexif()


def test_a_room_layer_keeps_its_clear_background(folders, capsys):
    inbox, out = folders
    room = Image.new("RGBA", (1400, 1200))
    room.paste("#806040", (300, 300, 1100, 900))
    room.save(inbox / "3d-step-1.webp", lossless=True)
    Image.new("RGB", (1400, 1200), "#806040").save(inbox / "3d-step-2.png")
    assert script.main(["--real"]) == 0
    rows = rows_in(out)
    assert (rows["3d-step-1"]["source"], rows["3d-step-1"]["treated"]) == ("qnc", False)
    for extension in ("avif", "webp"):
        with Image.open(out / f"3d-step-1-desktop-1400.{extension}") as image:
            pixels = image.convert("RGBA")
            assert pixels.getpixel((5, 5))[3] == 0 and pixels.getpixel((700, 600))[3] == 255
    said = capsys.readouterr().out.splitlines()
    assert [("NO CLEAR" in line) for line in said if "3d-step-" in line][:2] == [False, True]


def test_replacing_removes_only_that_slots_old_files(folders):
    inbox, out = folders
    out.mkdir()
    for name in ("tile-kids-desktop-1000.avif", "tile-sofas-desktop-1000.avif", "note.txt"):
        (out / name).write_bytes(b"old")
    Image.new("RGB", (400, 600)).save(inbox / "tile-kids.png")
    assert script.main(["tile-kids"]) == 0
    names = {path.name for path in out.iterdir()}
    assert "tile-kids-desktop-1000.avif" not in names
    assert {"tile-sofas-desktop-1000.avif", "note.txt"} <= names


def test_a_slot_with_no_picture_is_reported(folders, capsys):
    inbox, out = folders
    Image.new("RGB", (400, 600)).save(inbox / "tile-kids.png")
    assert script.main(["tile-sofas"]) == 1
    assert "NOT USED  tile-sofas" in capsys.readouterr().out
    assert not (out / "manifest.json").exists()


PAGE = "https://unsplash.com/photos/a-room-abc123"


def add(inbox, slot="tile-kids", colour="#806040"):
    Image.new("RGB", (400, 600), colour).save(inbox / f"{slot}.png")


def test_source_and_photographer_go_in_the_credits(folders, capsys):
    inbox, out = folders
    add(inbox)
    assert script.main(["tile-kids", "--source", PAGE, "--by", "A | B"]) == 0
    today = script.date.today().isoformat()
    credit = rows_in(out)["tile-kids"]["credit"]
    assert credit.pop("original")
    assert credit == {
        "source": PAGE, "by": "A | B", "licence": "Unsplash License", "added": today,
    }  # fmt: skip
    row = f"| tile-kids | Sample | {PAGE} | A \\| B | Unsplash License | {today} |"
    assert row in (out / "CREDITS.md").read_text(encoding="utf-8")
    assert "WARNING" not in capsys.readouterr().out


def test_the_same_picture_keeps_its_credit_and_another_does_not(folders, capsys):
    inbox, out = folders
    add(inbox)
    script.main(["tile-kids", "--source", PAGE, "--by", "Someone"])
    before = rows_in(out)["tile-kids"]["credit"]
    script.main([])
    script.main(["tile-kids", "--focus", "10,10"])
    assert rows_in(out)["tile-kids"]["credit"] == before
    capsys.readouterr()
    add(inbox, colour="#204060")
    assert script.main([]) == 0
    assert rows_in(out)["tile-kids"]["credit"]["source"] == ""
    assert "WARNING  tile-kids: a sample picture with no source" in capsys.readouterr().out
    assert "| Not given | Not given |" in (out / "CREDITS.md").read_text(encoding="utf-8")


def test_an_own_render_needs_no_page(folders, capsys):
    inbox, out = folders
    add(inbox)
    script.main(["tile-kids", "--source", "Own render", "--by", "Softverses"])
    credit = rows_in(out)["tile-kids"]["credit"]
    assert (credit["source"], credit["by"]) == ("Own render", "Softverses")
    assert credit["licence"] == "Own work"
    assert rows_in(out)["tile-kids"]["source"] == "sample"
    assert "WARNING" not in capsys.readouterr().out


def test_a_new_photo_page_drops_the_old_name_and_licence(folders):
    inbox, out = folders
    add(inbox)
    script.main(["tile-kids", "--source", PAGE, "--by", "Someone"])
    script.main(["tile-kids", "--source", "https://www.pexels.com/photo/1/"])
    credit = rows_in(out)["tile-kids"]["credit"]
    assert (credit["by"], credit["licence"]) == ("", "Pexels License")


def test_no_source_warning_for_real_photos_and_a_licence_one_for_other_sites(folders, capsys):
    inbox, out = folders
    add(inbox)
    script.main(["--real"])
    assert "WARNING" not in capsys.readouterr().out
    script.main(["tile-kids", "--source", "https://notunsplash.com/1"])
    assert "WARNING  tile-kids: no licence name" in capsys.readouterr().out
    script.main(["tile-kids", "--licence", "CC BY 4.0"])
    assert rows_in(out)["tile-kids"]["credit"]["licence"] == "CC BY 4.0"
    assert "WARNING" not in capsys.readouterr().out


@pytest.mark.parametrize(
    "arguments",
    [
        ["--source", PAGE],
        ["tile-kids", "tile-sofas", "--by", "Someone"],
        ["tile-kids", "--source", "photo.jpg"],
        ["tile-kids", "--samples", "--by", "Someone"],
    ],
)
def test_credits_are_for_one_slot_and_a_real_address(folders, arguments):
    with pytest.raises(SystemExit):
        script.main(arguments)


def test_launch_check_lists_the_samples_in_use_with_their_source(monkeypatch):
    set_rows(monkeypatch, hero_shop="qnc", tile_kids="sample", tile_sofas="sample")
    rows = home_pictures.manifest()
    rows["tile-kids"]["credit"] = {"source": PAGE, "by": "Someone"}
    rows["tile-sofas"]["credit"] = {"source": "", "by": ""}
    lines = launch.samples_in_use()
    assert f"shop by range, Kids (tile-kids): {PAGE}, Someone" in lines
    assert "shop by range, Sofas (tile-sofas): NO SOURCE RECORDED" in lines
    assert not any("(hero-shop)" in line for line in lines)
    needed = [row for slot, row in rows.items() if SLOTS[slot].needed]
    assert len(lines) == sum(row["source"] == "sample" for row in needed)


def test_the_3d_pictures_are_a_launch_warning_only(monkeypatch):
    """Production shows the plain band without them (test_plan_scene.py)."""
    layers = [f"3d-step-{n}" for n in (1, 2, 3, 4)]
    assert [n for n, slot in SLOTS.items() if not slot.needed and not slot.room] == layers
    set_rows(monkeypatch, **{name.replace("-", "_"): "sample" for name in layers})
    blocking = [what for _, what in launch.picture_slots()] + launch.samples_in_use()
    assert not any("3d-step" in what for what in blocking)
    warned = [items for title, items in launch.warnings() if "planner team" in title]
    assert [re.search(r"\(([\w-]+)\)$", what).group(1) for what in warned[0]] == layers
    # Each leaves the list once it is real; with all four, the group goes too.
    set_rows(monkeypatch, **{"3d_step_1": "qnc"})
    assert len(launch.scene_pictures()) == 3
    set_rows(monkeypatch, **{name.replace("-", "_"): "qnc" for name in layers})
    assert not any("planner team" in title for title, _ in launch.warnings())


ROOM_SLOTS = [
    f"3d-{room}-step-{n}"
    for room in ("kitchen", "bedroom", "dining", "living")
    for n in range(1, 5)
]


def test_each_room_has_four_slots_of_its_own():
    assert [name for name, slot in SLOTS.items() if slot.room] == ROOM_SLOTS
    for name in ROOM_SLOTS:
        slot = SLOTS[name]
        assert slot.room == name.split("-")[1]
        assert (slot.desktop.size, slot.phone, slot.clear) == ((1400, 1200), None, True)
        assert not slot.needed


def test_launch_check_has_one_warning_line_for_each_room(monkeypatch):
    def lines():
        return next((i for title, i in launch.warnings() if "each room" in title), [])

    monkeypatch.setattr(home_pictures, "manifest", lambda: {})
    assert lines()[0] == "Kitchen: 0 of 4 (3d-kitchen-step-1 to 3d-kitchen-step-4)"
    # The living room page uses the general set, which has its own list.
    assert [line.split(":")[0] for line in lines()] == ["Kitchen", "Bedroom", "Dining"]
    rows = {slot: {"source": "qnc"} for slot in ROOM_SLOTS if slot != "3d-dining-step-4"}
    monkeypatch.setattr(home_pictures, "manifest", lambda: rows)
    assert lines() == ["Dining: 3 of 4 (3d-dining-step-1 to 3d-dining-step-4)"]
    blocking = [what for _, what in launch.picture_slots()] + launch.samples_in_use()
    assert not any("3d-" in what for what in blocking)


def test_room_pictures_do_not_count_as_the_home_pages(folders, capsys):
    inbox, out = folders
    Image.new("RGBA", (1400, 1200)).save(inbox / "3d-kitchen-step-1.png")
    assert script.main([]) == 0
    assert list(rows_in(out)) == ["3d-kitchen-step-1"]
    assert script.weight()["phone"] == script.PRODUCTS_KB["phone"]
    with pytest.raises(SystemExit):  # there is no render of ours for it
        script.main(["3d-kitchen-step-1", "--samples"])


def test_files_made_at_the_same_time_keep_their_own_quality():
    picture = Image.linear_gradient("L").resize((280, 240)).convert("RGBA")
    _, files = script.make("3d-kitchen-step-1", "desktop", picture)
    name = home_pictures.file_name("3d-kitchen-step-1", "desktop", 280, "webp")
    alone = io.BytesIO()
    picture.copy().save(alone, "WEBP", quality=78, method=5)
    assert files[name] == alone.getvalue()


def test_the_3d_pictures_are_not_on_the_clients_list():
    """The planner team's list is docs/INTERNAL_TODO.md, which Git ignores."""
    needs = (ROOT / "docs" / "QNC_NEEDS.md").read_text(encoding="utf-8")
    assert "layered" not in needs and "Akhil" not in needs
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "/docs/INTERNAL_TODO.md" in ignored


def test_an_empty_inbox_says_what_to_do(folders, capsys):
    assert script.main([]) == 1
    said = capsys.readouterr().out
    assert "Put the pictures in" in said
    for slot in SLOTS:
        assert slot in said


def test_cut_keeps_the_focus_point():
    picture = Image.new("RGB", (300, 100), "#000000")
    picture.paste("#FFFFFF", (200, 0, 300, 100))
    assert script.cut(picture, (1, 1), (100, 50)).getpixel((50, 50)) == (255, 255, 255)
    assert script.cut(picture, (1, 1), (0, 50)).getpixel((50, 50)) == (0, 0, 0)
    assert script.cut(picture, (1, 1)).size == (100, 100)


def test_the_picture_folder_is_not_committed():
    assert "/home-pictures/" in (ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
