from django.db import migrations
from django.db.models import Q


def remove_numbeo_prices(apps, schema_editor):
    """Its terms allow neither commercial use without a licence nor automated reading."""

    prices = apps.get_model("culture", "TypicalPrice")
    prices.objects.filter(
        Q(source_name__istartswith="Numbeo") | Q(source_url__icontains="numbeo.com")
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("culture", "0012_big_mac_price_kind")]

    operations = [migrations.RunPython(remove_numbeo_prices, migrations.RunPython.noop)]
