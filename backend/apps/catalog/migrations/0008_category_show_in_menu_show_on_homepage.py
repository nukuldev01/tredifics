from django.db import migrations, models
from django.db.models import Count, Q


def default_homepage_tiles(apps, schema_editor):
    """Pre-tick 'Show on homepage' for the 6 categories with the most
    published products, so the homepage looks right straight after deploy.
    Admin can change this any time from Catalog -> Categories."""
    Category = apps.get_model("catalog", "Category")
    top = (
        Category.objects.filter(is_active=True)
        .annotate(n=Count("products", filter=Q(products__status="published")))
        .filter(n__gt=0)
        .order_by("-n", "name")[:6]
    )
    Category.objects.filter(pk__in=[c.pk for c in top]).update(show_on_homepage=True)


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0007_alter_productimage_image"),
    ]

    operations = [
        migrations.AddField(
            model_name="category",
            name="show_in_menu",
            field=models.BooleanField(
                default=True,
                help_text="Show this category in the website header menu and footer.",
            ),
        ),
        migrations.AddField(
            model_name="category",
            name="show_on_homepage",
            field=models.BooleanField(
                default=False,
                help_text="Show this category as a tile in 'Shop by Category' on the homepage.",
            ),
        ),
        migrations.RunPython(default_homepage_tiles, migrations.RunPython.noop),
    ]
