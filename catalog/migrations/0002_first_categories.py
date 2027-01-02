"""The five shop categories (PRD CAT-01), in the menu's order, and the codes that no product may
have. Their intro texts stay blank until QNC sends them. Sub-categories come from QNC's list."""

from django.db import migrations

CATEGORIES = [
    ("steel", "Steel furniture"),
    ("wooden", "Wooden furniture"),
    ("sofas", "Sofas"),
    ("kids", "Kids furniture"),
    ("accessories", "Accessories"),
]


def add(apps, schema_editor):
    Category = apps.get_model("catalog", "Category")
    for number, (slug, name) in enumerate(CATEGORIES, start=1):
        # Migration models have no save() of their own, so the path is set here.
        Category.objects.get_or_create(
            path=slug, defaults={"slug": slug, "name": name, "sort_order": number}
        )
    apps.get_model("catalog", "SkuRegistry").objects.get_or_create(
        code="DELIVERY", defaults={"kind": "reserved"}
    )


class Migration(migrations.Migration):
    dependencies = [("catalog", "0001_catalogue")]

    # Going back removes nothing: staff may have changed them, and products may use them.
    operations = [migrations.RunPython(add, migrations.RunPython.noop)]
