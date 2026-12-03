from django.db import migrations
from django.db.models import Q

# COD is not offered, so hide the auto-generated "Is COD available?" FAQ
# that every product carries. Rows are only deactivated (reversible).
COD_Q = Q(question__icontains="cod available") | Q(question__icontains="cash on delivery")


def hide(apps, schema_editor):
    apps.get_model("catalog", "ProductFAQ").objects.filter(COD_Q).update(is_active=False)


def unhide(apps, schema_editor):
    apps.get_model("catalog", "ProductFAQ").objects.filter(COD_Q).update(is_active=True)


class Migration(migrations.Migration):
    dependencies = [("catalog", "0009_category_size_chart")]
    operations = [migrations.RunPython(hide, unhide)]
