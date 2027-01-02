"""Every check of a filled spreadsheet, and the changes that an import would make.

run() saves nothing. It returns a Plan: the problems, each with its row and column, the changes
in words, and the products ready for save.py. An import saves only a plan that has no errors.

A blank cell changes nothing and CLEAR empties. A product's own columns may be blank on some of
its rows; where they are filled in, they must agree.
"""

import datetime
import hashlib
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path, PurePosixPath

from django.apps import apps
from django.core.exceptions import ValidationError
from django.db.models import F
from django.utils.text import slugify

from catalog.models import Colour, Material, Product, ProductVariant
from catalog.spreadsheet import workbook
from catalog.spreadsheet.columns import (
    BY_KEY,
    CLEAR,
    COLOURS,
    EXAMPLE_PREFIX,
    GST_RATES,
    PRODUCT_KEYS,
    categories,
    lists,
    same,
)
from core import pictures
from core.templatetags.money import inr
from core.units import Unit

NUMBER = re.compile(r"-?(\d+|\d{1,3}(,\d{2,3})*,\d{3})(\.\d+)?")
# CODE.jpg, CODE_1.jpg, CODE_2.jpg. Codes have no underscore.
BY_CODE = re.compile(r"([^_]+?)(?:_(\d{1,4}))?\.[a-z0-9]+")
NOT_PICTURES = ("thumbs.db", "desktop.ini", ".ds_store")
# Kept with a cell that can't be used, so that one mistake is reported once.
BAD = object()


@dataclass
class VariantPlan:
    row: int
    variant: ProductVariant
    new: bool
    fields: set = field(default_factory=set)  # What changes on an existing one.


@dataclass
class Picture:
    """One photo of a product or variant, in its place: a file, or one that is there already."""

    path: Path | None = None
    sha256: str = ""
    image: object = None
    alt: str | None = None  # None leaves it as it is.


@dataclass
class ProductPlan:
    row: int
    product: Product
    new: bool
    fields: set = field(default_factory=set)
    also_in: list | None = None  # None: unchanged. The same for the next two.
    sizes: list | None = None
    variants: list[VariantPlan] = field(default_factory=list)
    # {None for the product, or a variant's SKU: every photo it will have}. Left out: unchanged.
    pictures: dict = field(default_factory=dict)


@dataclass
class Plan:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    changes: list[str] = field(default_factory=list)
    # Rows of new products that have only a suggested category: an import is refused.
    waiting: list[int] = field(default_factory=list)
    products: list[ProductPlan] = field(default_factory=list)

    def count(self) -> str:
        new = sum(p.new for p in self.products)
        variants = [v for p in self.products for v in p.variants]
        new_variants = sum(v.new for v in variants)
        return (
            f"{len(self.products)} products ({new} new) and {len(variants)} variants "
            f"({new_variants} new)."
        )


def run(path, folder=None, with_stock=False) -> Plan:
    sheet = workbook.read(path)
    if sheet.problems:
        return Plan(errors=sheet.problems)
    return _Check(sheet, folder, with_stock).run()


class CellError(Exception):
    pass


# ---------- Reading one cell ----------


def _text(value) -> str:
    if isinstance(value, (datetime.date, datetime.time, datetime.timedelta)):
        raise CellError("Excel turned this into a date. Format the cell as Text and type it again.")
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def _number(value) -> Decimal:
    if isinstance(value, (bool, datetime.date, datetime.time, datetime.timedelta)):
        raise CellError("This must be a number.")
    text = str(value)
    if isinstance(value, str):
        text = value.replace("₹", "").replace(" ", "")
        if not NUMBER.fullmatch(text):
            raise CellError(f'"{value}" is not a number. Type digits only.')
    try:
        number = Decimal(text.replace(",", ""))
    except InvalidOperation:
        raise CellError("This must be a number.") from None
    if not number.is_finite():
        raise CellError("This must be a number.")
    if number < 0:
        raise CellError("This can't be below 0.")
    return number


def _millimetres(value) -> int:
    number = _number(value) * 10
    if number != number.to_integral_value():
        raise CellError("Give centimetres with at most one decimal place, such as 45.5.")
    if not 0 < number <= 100_000:
        raise CellError("This size can't be right. It must be in centimetres.")
    return int(number)


def _parts(value) -> list[str]:
    return [part.strip() for part in re.split(r"[;\n]", _text(value)) if part.strip()]


def _lines(value) -> str:
    return "\n".join(line.strip() for line in _text(value).split("\n") if line.strip())


def _slug(value) -> str:
    slug = slugify(_text(value))
    if not slug:
        raise CellError("Use English letters or numbers.")
    return slug


def _sizes(value) -> list[tuple[str, int]]:
    sizes = []
    for part in _parts(value):
        label, colon, size = part.rpartition(":")
        label = label.strip()
        if not colon or not label:
            raise CellError(f'"{part}" needs a name, a colon and centimetres: Seat height: 44.')
        if len(label) > 60:
            raise CellError(f'The name "{label[:20]}..." is longer than 60 letters.')
        if same(label) in {same(name) for name, _ in sizes}:
            raise CellError(f'"{label}" is there twice.')
        sizes.append((label, _millimetres(re.sub(r"\s*cm$", "", size.strip(), flags=re.I))))
    return sizes


def _money(value) -> Decimal:
    number = _number(value)
    if number == 0:
        raise CellError("This must be more than 0.")
    return number


def _whole(value) -> int:
    number = _number(value)
    if number != number.to_integral_value():
        raise CellError("This must be a whole number.")
    return int(number)


def _rate(value) -> Decimal:
    if isinstance(value, str):
        value = value.replace("%", "")
    number = _number(value)
    if 0 < number < 1:
        percent = f"{(number * 100).normalize():f}"
        raise CellError(
            f"This is {number}, which is what Excel keeps for {percent}%. Type {percent}, "
            "without the % sign."
        )
    return number


def _yes_no(value) -> bool:
    answer = _text(value).strip().casefold()
    if answer not in ("yes", "no"):
        raise CellError("Choose Yes or No.")
    return answer == "yes"


def _hex(value) -> str:
    text = _text(value).upper()
    if not re.fullmatch(r"#[0-9A-F]{6}", text):
        raise CellError("Use a # and six digits, such as #26364F.")
    return text


def _unit(value) -> str:
    unit = _text(value).casefold()
    if unit not in Unit.values:
        raise CellError(f"Choose from the list: {', '.join(Unit.values)}.")
    return unit


def _code_type(value) -> str:
    kind = _text(value).casefold()
    if kind not in ("hsn", "sac"):
        raise CellError("Choose HSN or SAC.")
    return kind


READERS = {
    "code": _text,
    "text": _text,
    "lines": _lines,
    "slug": _slug,
    "cm": _millimetres,
    "sizes": _sizes,
    "money": _money,
    "whole": _whole,
    "rate": _rate,
    "yes_no": _yes_no,
    "hex": _hex,
    "unit": _unit,
    "code_type": _code_type,
    "files": _parts,
    "alts": lambda value: [part.strip() for part in re.split(r"[;\n]", _text(value))],
}


def _shown(value) -> str:
    """A value in the list of changes."""
    if value is None or value == "" or value == []:
        return "blank"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, int):
        return str(value)
    if isinstance(value, Decimal):
        return f"{value.normalize():f}"
    text = " / ".join(str(value).split("\n"))
    return f'"{text[:57]}..."' if len(text) > 60 else f'"{text}"'


# ---------- The whole file ----------


class _Check:
    def __init__(self, sheet, folder, with_stock):
        self.sheet = sheet
        self.with_stock = with_stock
        self.plan = Plan()
        self.problems: list[tuple[int, str]] = []  # Errors, sorted by row at the end.
        self.notes: list[tuple[int, str]] = []
        self.categories = {same(label): c for label, c in categories().items()}
        self.materials = {same(m.name): m for m in Material.objects.all()}
        self.colours = {same(c.name): c for c in Colour.objects.all()}
        self.known_materials = {same(name): name for name in lists()["Material"]}
        self.standard_colours = {same(name): (name, code) for name, code in COLOURS.items()}
        self.new_categories = []
        self.slugs: set[str] = set()
        self.stock_left = self.pictures_left = 0
        self.folder = Path(folder) if folder else None
        self.files: dict[str, Path] = {}
        self.named: dict[str, list] = {}  # {code: [(number, file)]}, from the file names
        self.used: set[str] = set()
        self.checked: dict[str, str | None] = {}

    # ----- Reporting -----

    def _where(self, row, key):
        if not key:
            return f"Row {row}"
        letter = self.sheet.letters.get(key)
        column = f"column {letter}" if letter else "missing column"
        return f"Row {row}, {column} ({BY_KEY[key].heading})"

    def error(self, row, key, text):
        self.problems.append((row, f"{self._where(row, key)}: {text}"))

    def warn(self, row, key, text):
        self.notes.append((row, f"{self._where(row, key)}: {text}"))

    # ----- The steps -----

    def run(self) -> Plan:
        self._find_files()
        rows = self._read_cells()
        groups: dict[str, list] = {}
        for row, values in rows:
            if isinstance(values.get("code"), str):
                groups.setdefault(values["code"], []).append((row, values))
        self._check_codes(rows)
        skus = [v["sku"] for _, v in rows if isinstance(v.get("sku"), str)]
        found = (
            Product.objects.filter(sku__in=groups)
            .select_related("category__parent", "material", "colour")
            .prefetch_related("also_in__parent", "dimensions", "images", "variants__images")
        )
        # MySQL ignores capitals, so the codes are compared again here.
        products = {p.sku: p for p in found if p.sku in groups}
        variants = ProductVariant.objects.by_sku(skus)
        for code, group in groups.items():
            self._product(code, group, products.get(code), variants)
        self._planner_codes([*groups, *skus])
        self._finish()
        return self.plan

    def _read_cells(self):
        rows = []
        for line in self.sheet.rows:
            for key, text in line.bad.items():
                self.error(line.number, key, text)
            values = {key: BAD for key in line.bad if key}
            for key, cell in line.cells.items():
                values[key] = self._cell(line.number, key, cell)
            for key in ("code", "sku"):
                if key not in values:
                    self.error(line.number, key, "This is needed on every row.")
            rows.append((line.number, values))
        return rows

    def _cell(self, row, key, cell):
        column = BY_KEY[key]
        if cell == CLEAR:
            if column.clears:
                return CLEAR
            self.error(row, key, f"{CLEAR} can't be used here.")
            return BAD
        try:
            if column.kind == "category":
                return self._category(cell)
            if column.kind == "categories":
                found = []
                for part in _parts(cell):
                    category = self._category(part)
                    if category not in found:
                        found.append(category)
                return found
            if column.kind in ("material", "colour"):
                return " ".join(_text(cell).split())
            return READERS[column.kind](cell)
        except CellError as error:
            self.error(row, key, str(error))
            return BAD

    def _category(self, value):
        text = _text(value)
        category = self.categories.get(same(re.sub(r"\s*>\s*", " > ", text)))
        if category is None:
            raise CellError(f'"{text}" is not in the list of categories on the Lists sheet.')
        if category.pk is None and category not in self.new_categories:
            self.new_categories.append(category)
        return category

    def _check_codes(self, rows):
        seen = {}
        codes = {v["code"]: row for row, v in reversed(rows) if isinstance(v.get("code"), str)}
        for row, values in rows:
            sku = values.get("sku")
            if not isinstance(sku, str):
                continue
            if sku.casefold() in seen:
                self.error(row, "sku", f"{sku} is also on row {seen[sku.casefold()]}.")
                values["sku"] = BAD
            elif sku in codes:
                self.error(row, "sku", f"{sku} is a product code. Add to it, such as {sku}-STD.")
                values["sku"] = BAD
            else:
                seen[sku.casefold()] = row

    # ----- One product -----

    def _merge(self, group) -> dict[str, tuple[int, object]]:
        """{column: (row, value)} for the product's columns, from the first row that has each."""
        merged = {}
        for row, values in group:
            for key in PRODUCT_KEYS:
                if key not in values or values[key] is BAD:
                    continue
                if key not in merged:
                    merged[key] = (row, values[key])
                elif merged[key][1] != values[key]:
                    self.error(
                        row, key,
                        f"This differs from row {merged[key][0]}, which is the same product. "
                        "Leave it blank here, or make both the same.",
                    )  # fmt: skip
        return merged

    def _product(self, code, group, product, variants):
        first = group[0][0]
        if code.upper().startswith(EXAMPLE_PREFIX):
            for row, _ in group:
                self.error(row, "code", "This is the example from the guide. Delete this row.")
            return
        new = product is None
        values = self._merge(group)
        # Cells that can't be used are reported already: don't ask for them again.
        bad = {key for _, row_values in group for key, value in row_values.items() if value is BAD}
        plan = ProductPlan(first, product or Product(sku=code), new)
        product = plan.product
        changes = []

        def change(key, old, value):
            changes.append((key, old, value))

        for key, (_row, value) in values.items():
            column = BY_KEY[key]
            if not column.field or key in ("material", "colour", "category"):
                continue
            model_field = Product._meta.get_field(column.field)
            if value == CLEAR:
                value = None if model_field.null else ""
            old = None if new else getattr(product, column.field)
            if new or self._differs(old, value):
                setattr(product, column.field, value)
                plan.fields.add(column.field)
                change(key, old, value)
        self._suggested_category(plan, values, bad)
        self._set_category(plan, values, change)
        self._set_material(plan, values, change)
        self._set_colour(plan, values, bad, change)
        self._set_lists(plan, values, change)
        if new:
            for key in ("name", "category"):
                waits = key == "category" and "suggested_category" in values
                if key not in values and key not in bad and not waits:
                    self.error(first, key, "A new product needs this.")
            self._set_slug(product)
        self._validate(product, values, first, bad)
        if product.unit in (Unit.RFT, Unit.SQFT) and "unit" in plan.fields:
            self.warn(
                values["unit"][0], "unit",
                "Products sold by this unit are for the 3D planner. They don't show in the shop.",
            )  # fmt: skip
        if "gst_rate" in plan.fields and product.gst_rate not in (None, *GST_RATES):
            self.warn(
                values["gst_rate"][0], "gst_rate",
                f"{_shown(product.gst_rate)}% is not a usual rate. Check it with the accountant.",
            )  # fmt: skip

        lines = self._variants(plan, group, variants)
        lines += self._pictures(plan, values, group)
        self._describe(plan, changes, lines)
        self._needs(plan)
        self.plan.products.append(plan)

    @staticmethod
    def _differs(old, value):
        if isinstance(old, str) and isinstance(value, str):
            # Text typed in the admin may have other line ends or spaces at the ends of lines.
            def tidy(text):
                return "\n".join(line.strip() for line in text.splitlines()).strip()

            return tidy(old) != tidy(value)
        return old != value

    def _suggested_category(self, plan, values, bad):
        """Used only for a new product with no category: once the category is there, by its full
        name or its own, the product goes in it. Until then the product waits."""
        if "suggested_category" not in values or "category" in bad:
            return
        row, text = values["suggested_category"]
        wanted = same(re.sub(r"\s*>\s*", " > ", text))
        found = [c for label, c in self.categories.items() if wanted in (label, same(c.name))]
        given = values["category"][1] if "category" in values else None
        if given is None and not plan.new:
            given = plan.product.category
        if given is not None:
            if given not in found:
                self.warn(
                    row, "suggested_category",
                    f'"{text}" is suggested. The product is in {given}, so this is not used.',
                )  # fmt: skip
        elif len(found) == 1:
            values["category"] = (row, self._category(str(found[0])))
        else:
            self.plan.waiting.append(row)
            self.warn(
                row, "suggested_category",
                f'"{text}" is only suggested, so this product waits. '
                + ("More than one category has this name: write it as Steel furniture > Bunk beds."
                   if found else "Add the category on the website, or choose one from the list.")
                + " Until then the file can't be imported.",
            )  # fmt: skip

    def _set_category(self, plan, values, change):
        _row, category = values.get("category", (None, None))
        if category is None:
            return
        old = None if plan.new else plan.product.category
        if old != category or category.pk is None:
            plan.product.category = category
            plan.fields.add("category")
            change("category", old, category)

    def _set_material(self, plan, values, change):
        if "material" not in values:
            return
        row, name = values["material"]
        old = plan.product.material
        if name == CLEAR:
            material = None
        else:
            key = same(name)
            material = self.materials.get(key)
            if material is None:
                if len(name) > 60:
                    self.error(row, "material", "Use at most 60 letters.")
                    return
                material = Material(name=self.known_materials.get(key, name))
                self.materials[key] = material
                if key not in self.known_materials:
                    self.warn(row, "material", f'"{name}" is a new material. Check its spelling.')
        if old is not material and old != material:
            plan.product.material = material
            plan.fields.add("material")
            change("material", old, material)

    def _set_colour(self, plan, values, bad, change):
        square_row, square = values.get("colour_square", (None, None))
        if "colour" not in values:
            old = plan.product.colour
            if square and "colour" not in bad and (old is None or old.hex.upper() != square):
                self.error(square_row, "colour_square", "Fill in the colour's name as well.")
            return
        row, name = values["colour"]
        old = plan.product.colour
        if name == CLEAR:
            colour = None
        else:
            key = same(name)
            colour = self.colours.get(key)
            if colour is None:
                name, standard = self.standard_colours.get(key, (name, None))
                if len(name) > 60:
                    self.error(row, "colour", "Use at most 60 letters.")
                    return
                if not square and not standard:
                    if "colour_square" not in bad:
                        self.error(
                            row, "colour",
                            f'"{name}" is not in the list. Choose one that is, or fill in '
                            f'"{BY_KEY["colour_square"].heading}" as well.',
                        )  # fmt: skip
                    return
                colour = Colour(name=name, hex=square or standard)
                self.colours[key] = colour
            if square and colour.hex.upper() != square:
                self.error(
                    square_row, "colour_square",
                    f"{colour.name} is already {colour.hex.upper()}. Leave this blank, or use "
                    "another colour name.",
                )  # fmt: skip
                return
        if old is not colour and old != colour:
            plan.product.colour = colour
            plan.fields.add("colour")
            change("colour", old, colour)

    def _set_lists(self, plan, values, change):
        if "also_in" in values:
            _row, wanted = values["also_in"]
            wanted = [] if wanted == CLEAR else wanted
            wanted = [c for c in wanted if c != getattr(plan.product, "category", None)]
            old = [] if plan.new else list(plan.product.also_in.all())
            if {id(c) if c.pk is None else c.pk for c in wanted} != {c.pk for c in old}:
                plan.also_in = wanted
                change("also_in", "; ".join(map(str, old)), "; ".join(map(str, wanted)))
        if "other_sizes" in values:
            _row, wanted = values["other_sizes"]
            wanted = [] if wanted == CLEAR else wanted
            old = []
            if not plan.new:
                old = [
                    (d.label, d.value_mm)
                    for d in plan.product.dimensions.all()
                    if d.variant_id is None
                ]
            if wanted != old:
                plan.sizes = wanted
                change("other_sizes", size_text(old), size_text(wanted))

    def _set_slug(self, product):
        """The product's address, from its name. Renaming it later leaves the address."""
        code = slugify(product.sku)
        slug = slugify(product.name)[:200].strip("-") or code
        if slug in self.slugs or Product.objects.filter(slug=slug).exists():
            slug = f"{slug[: 199 - len(code)]}-{code}"
        self.slugs.add(slug)
        product.slug = slug

    def _validate(self, product, values, first, bad):
        """The model's own checks, each reported at its cell."""
        columns = {c.field: c.key for c in BY_KEY.values() if c.key in PRODUCT_KEYS and c.field}
        # New categories, materials and colours have no row in the database yet.
        skip = {"category", "material", "colour"}
        skip |= {name for name, key in columns.items() if key in bad}
        if not product.name:
            skip.add("name")  # Reported already.
        found = {}
        for check in (lambda: product.clean_fields(exclude=skip), product.clean):
            try:
                check()
            except ValidationError as error:
                for name, messages in error.message_dict.items():
                    found.setdefault(name, messages)
        for name, messages in found.items():
            key = "code" if name in ("sku", "slug") else columns.get(name, "code")
            if key in bad or (name == "hsn_code" and bad & {"hsn_code", "code_type"}):
                continue
            row = values[key][0] if key in values else first
            self.error(row, key, _plain(messages))

    # ----- Its variants -----

    def _variants(self, plan, group, known) -> list[str]:
        existing = [] if plan.new else list(plan.product.variants.all())
        lines = []
        defaults = []
        refused = set()
        for row, values in group:
            sku = values.get("sku")
            if not isinstance(sku, str):
                continue
            variant = known.get(sku)
            if variant and variant.product.sku != plan.product.sku:
                self.error(row, "sku", f"{sku} belongs to the product {variant.product.sku}.")
                continue
            made = VariantPlan(row, variant or ProductVariant(sku=sku), variant is None)
            lines += self._variant(made, values)
            plan.variants.append(made)
            if values.get("default") is True:
                defaults.append(made)
            elif values.get("default") is False:
                refused.add(sku)

        for extra in defaults[1:]:
            self.error(
                extra.row, "default",
                f"Row {defaults[0].row} is already the one shown first. Only one can be.",
            )  # fmt: skip
        old = next((v for v in existing if v.is_default), None)
        if defaults:
            chosen = defaults[0]
            if old is None or old.sku != chosen.variant.sku:
                self._set(chosen, "is_default", True)
                if old:
                    lines.append(f"{chosen.variant.sku} is shown first, in place of {old.sku}")
        elif old is None or old.sku in refused:
            chosen = next((v for v in plan.variants if v.variant.sku not in refused), None)
            if old is None and chosen:
                self._set(chosen, "is_default", True)
            elif plan.variants:
                row = next((v.row for v in plan.variants if v.variant.sku in refused), plan.row)
                self.error(row, "default", "One version must be shown first. Type Yes on it.")

        labels = {v.sku: (v.size_label, v.is_active) for v in existing}
        labels |= {
            v.variant.sku: (v.variant.size_label, v.variant.is_active) for v in plan.variants
        }
        texts = [same(label) for label, active in labels.values() if active]
        if len(texts) > 1 and (len(set(texts)) < len(texts) or "" in texts):
            self.warn(
                plan.row, "size_label",
                f"{plan.product.sku} has {len(texts)} versions, and customers can't tell all "
                "of them apart. Give each its own text.",
            )  # fmt: skip
        elif len(texts) > 1 and not plan.product.option_label:
            self.warn(
                plan.row, "option_label", "This product has a choice, and the choice has no name."
            )
        return lines

    @staticmethod
    def _set(plan, name, value):
        setattr(plan.variant, name, value)
        plan.fields.add(name)

    def _variant(self, plan, values) -> list[str]:
        variant, lines = plan.variant, []
        old_price = None if plan.new else variant.price

        def set_field(key, value):
            column = BY_KEY[key]
            name = column.field or "track_stock"
            if value == CLEAR:
                value = None if variant._meta.get_field(name).null else ""
            old = getattr(variant, name)
            if plan.new or self._differs(old, value):
                self._set(plan, name, value)
                if not plan.new:
                    if column.kind == "money":
                        old, value = inr(old) or "blank", inr(value) or "blank"
                        lines.append(f"{variant.sku}, {column.heading}: {old} to {value}")
                        return
                    shown = (old, value) if name != "track_stock" else (not old, not value)
                    lines.append(
                        f"{variant.sku}, {column.heading}: {_shown(shown[0])} to {_shown(shown[1])}"
                    )

        for key in (
            "size_label", "variant_width", "variant_depth", "variant_height", "price", "mrp",
            "lead_time_days", "active",
        ):  # fmt: skip
            if key in values and values[key] is not BAD:
                set_field(key, values[key])
        if "made_to_order" in values and values["made_to_order"] is not BAD:
            set_field("made_to_order", not values["made_to_order"])
        stock = values.get("stock")
        if stock is not None and stock is not BAD:
            if plan.new or self.with_stock:
                set_field("stock", stock)
            elif stock != variant.stock_qty:
                self.stock_left += 1
        if plan.new:
            if "price" not in values:
                self.error(plan.row, "price", "A new row needs a price.")
            if stock is None and variant.track_stock and "made_to_order" not in values:
                self.warn(plan.row, "stock", "With no stock, this will show as Out of stock.")

        bad = {key for key, value in values.items() if value is BAD}
        names = {c.field: key for key, c in BY_KEY.items() if c.field and key not in PRODUCT_KEYS}
        skip = {"product", *(name for name, key in names.items() if key in bad)}
        if "price" not in values and plan.new:
            skip.add("price")
        found = {}
        for check in (lambda: variant.clean_fields(exclude=skip), variant._check_sku):
            try:
                check()
            except ValidationError as error:
                for name, messages in error.message_dict.items():
                    found.setdefault(name, messages)
        for name, messages in found.items():
            self.error(plan.row, names.get(name, "sku"), _plain(messages))
        if (
            variant.mrp is not None
            and variant.price is not None
            and not bad & {"mrp", "price"}
            and variant.mrp < variant.price
        ):
            self.error(
                plan.row, "mrp" if "mrp" in values else "price",
                f"The price ({inr(variant.price)}) is above the MRP ({inr(variant.mrp)}).",
            )  # fmt: skip
        elif not plan.new and "price" in plan.fields and variant.price * 2 <= old_price:
            self.warn(
                plan.row, "price",
                f"The price falls from {inr(old_price)} to {inr(variant.price)}. Is that right?",
            )  # fmt: skip
        return lines

    # ----- Pictures -----

    def _find_files(self):
        if not self.folder:
            return
        if not self.folder.is_dir():
            self.problems.append((0, f"There is no folder {self.folder}."))
            self.folder = None
            return
        for path in sorted(self.folder.iterdir()):
            if path.is_dir():
                self.notes.append((MANY, f"Pictures: the folder {path.name} was not looked in."))
            elif path.name.casefold() in NOT_PICTURES or path.name.startswith("."):
                continue
            elif path.name.casefold() in self.files:
                self.problems.append((0, f"Pictures: two files are called {path.name}."))
            else:
                self.files[path.name.casefold()] = path
                if match := BY_CODE.fullmatch(path.name.casefold()):
                    numbered = (int(match[2] or 0), path.name.casefold())
                    self.named.setdefault(match[1], []).append(numbered)

    def _by_code(self, code) -> list[str]:
        """The files named CODE.jpg, CODE_1.jpg, CODE_2.jpg..., in order."""
        return [name for _, name in sorted(self.named.get(code.casefold(), ()))]

    def _file(self, row, name) -> Picture | None:
        """A file from the folder, checked. None when it can't be used, which is reported once."""
        path = self.files[name]
        self.used.add(name)
        if name not in self.checked:
            self.checked[name] = None
            try:
                with path.open("rb") as file:
                    data = file.read(pictures.MAX_BYTES + 1)
                if len(data) > pictures.MAX_BYTES:
                    pictures.refuse_size(path.stat().st_size)
                checked, _picture = pictures.read(data)
            except ValidationError as error:
                self.error(row, "pictures", f"{path.name}: {' '.join(error.messages)}")
            except OSError:
                self.error(row, "pictures", f"{path.name}: this file can't be opened.")
            else:
                self.checked[name] = hashlib.sha256(data).hexdigest()
                if checked.warning:
                    self.warn(row, "pictures", f"{path.name}: {checked.warning}")
        sha256 = self.checked[name]
        return Picture(path=path, sha256=sha256) if sha256 else None

    def _pictures(self, plan, values, group) -> list[str]:
        lines = []
        product = plan.product
        images = [] if plan.new else list(product.images.all())
        current = [image for image in images if image.variant_id is None]
        row, names = values.get("pictures", (plan.row, None))
        wanted = None
        if names == CLEAR:
            wanted = []
        elif names is not None:
            wanted = self._named(row, names, current)
        elif found := self._by_code(product.sku):
            wanted = [self._file(row, name) for name in found]
        lines += self._place(plan, None, wanted, current, product.sku)

        if "alt_text" in values:
            alt_row, alts = values["alt_text"]
            target = plan.pictures.get(None) or [
                Picture(image=i, sha256=i.sha256) for i in current if None not in plan.pictures
            ]
            if alts == CLEAR:
                alts = [""] * len(target)
                clear = True
            else:
                clear = False
            unknown = names not in (None, CLEAR) and (wanted is None or None in wanted)
            if any(len(alt) > 200 for alt in alts):
                self.error(alt_row, "alt_text", "Use at most 200 letters for each picture.")
            elif len(alts) > len(target) and any(alts[len(target) :]):
                # Without the folder, or with a file that can't be used, the number isn't known.
                if not unknown:
                    self.error(
                        alt_row, "alt_text",
                        f"There are {len(alts)} texts and {len(target)} pictures.",
                    )  # fmt: skip
            else:
                changed = 0
                for picture, alt in zip(target, alts, strict=False):
                    old = picture.image.alt_text if picture.image else ""
                    if (alt or clear) and alt != old:
                        picture.alt = alt
                        changed += 1
                if changed:
                    plan.pictures[None] = target
                    if not plan.new:
                        lines.append(f"{product.sku}, {BY_KEY['alt_text'].heading}: changed")

        for made in plan.variants:
            sku = made.variant.sku
            if found := self._by_code(sku):
                mine = [i for i in images if not made.new and i.variant_id == made.variant.pk]
                files = [self._file(made.row, name) for name in found]
                lines += self._place(plan, sku, files, mine, sku)
        return lines

    def _named(self, row, names, current) -> list | None:
        """The pictures in the Pictures column: files in the folder, or ones already there."""
        there = {PurePosixPath(image.original.name).name.casefold(): image for image in current}
        wanted, seen = [], set()
        for name in names:
            key = name.casefold()
            if key in seen:
                self.error(row, "pictures", f"{name} is there twice.")
                return None
            seen.add(key)
            if key in self.files:
                wanted.append(self._file(row, key))
            elif key in there:
                wanted.append(Picture(image=there[key], sha256=there[key].sha256))
            elif self.folder:
                self.error(row, "pictures", f"There is no file {name} in the pictures folder.")
                wanted.append(None)
            else:
                self.pictures_left += 1
                return None
        return wanted

    def _place(self, plan, owner, wanted, current, code) -> list[str]:
        """Match the wanted pictures with the ones already there, by content."""
        if wanted is None or None in wanted:
            return []
        left = list(current)
        for picture in wanted:
            if picture.image in left:
                left.remove(picture.image)
        for picture in wanted:
            if picture.image is None:
                picture.image = next((i for i in left if i.sha256 == picture.sha256), None)
                if picture.image:
                    left.remove(picture.image)
        if [p.image for p in wanted] == current:
            return []
        plan.pictures[owner] = wanted
        new = sum(p.image is None for p in wanted)
        parts = [f"{new} new"] if new else []
        parts += [f"{len(left)} removed"] if left else []
        return [f"{code}, Pictures: {', '.join(parts) or 'a new order'}"]

    # ----- The end -----

    def _describe(self, plan, changes, lines):
        product = plan.product
        if plan.new:
            self.plan.changes.append(f"New product {product.sku}: {product.name}")
        for key, old, value in changes if not plan.new else ():
            self.plan.changes.append(
                f"{product.sku}, {BY_KEY[key].heading}: {self._words(key, old)} to "
                f"{self._words(key, value)}"
            )
        for made in plan.variants:
            if made.new:
                self.plan.changes.append(
                    f"New variant {made.variant.sku}: {inr(made.variant.price)}"
                )
        self.plan.changes += lines

    @staticmethod
    def _words(key, value):
        if BY_KEY[key].kind == "cm" and value:
            return f"{centimetres(value)} cm"
        return _shown(value)

    def _needs(self, plan):
        """What is still missing before staff can put a new product on the website."""
        if not plan.new:
            return
        product = plan.product
        needs = []
        if not product.hsn_code:
            needs.append("a tax code")
        if product.gst_rate is None:
            needs.append("a GST rate")
        if not any(plan.pictures.values()):
            needs.append("a picture")
        if needs:
            self.warn(plan.row, None, f"Before {product.sku} can be shown it needs {_and(needs)}.")

    def _planner_codes(self, skus):
        """The planner also finds a 3D model by its own item codes, so a store SKU that equals one
        would show that item's model (docs/S2_PLAN.md section 3)."""
        if not apps.is_installed("planner"):
            return
        items = apps.get_model("planner", "CatalogueItem").objects.filter(sku__in=skus)
        for code in items.exclude(store_sku=F("sku")).values_list("sku", flat=True):
            self.notes.append(
                (
                    MANY,
                    f"{code} is also the code of a 3D planner item. Check with its team.",
                )
            )

    def _finish(self):
        for name, path in self.files.items():
            if name not in self.used:
                self.notes.append((MANY, f"Pictures: {path.name} is not used by any row."))
        if self.pictures_left:
            self.notes.append(
                (MANY, "Pictures were not checked or changed. Give the folder with --pictures.")
            )
        if self.stock_left:
            self.notes.append(
                (MANY, f"The stock of {self.stock_left} variants differs and was left as it is. "
                 "--with-stock changes it.")
            )  # fmt: skip
        new = [f"New category {category}" for category in self.new_categories]
        for label, items in (("material", self.materials), ("colour", self.colours)):
            for item in items.values():
                if item.pk is None:
                    new.append(f"New {label} {item.name}")
        self.plan.changes[:0] = new
        self.plan.errors = [text for _, text in sorted(self.problems, key=lambda p: p[0])]
        self.plan.warnings = [text for _, text in sorted(self.notes, key=lambda p: p[0])]


MANY = 10**9  # Sorts notes about the whole file after those about rows.


def _and(words):
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


def _plain(messages) -> str:
    """The models' messages, without field names."""
    text = " ".join(messages)
    for name, words in {"'hsn_code'": "the tax code", "'gst_rate'": "the GST rate"}.items():
        text = text.replace(name, words)
    return text[:1].upper() + text[1:]


def centimetres(mm) -> str:
    return f"{Decimal(mm) / 10:f}".removesuffix(".0")


def size_text(sizes) -> str:
    return "; ".join(f"{label}: {centimetres(mm)}" for label, mm in sizes)
