import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Add ticket type to discount requirements (nullable until converted from concession types)"""

    dependencies = [
        ("discounts", "0005_alter_discountrequirement_number"),
        ("tickets", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="discountrequirement",
            name="ticket_type",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.CASCADE,
                related_name="discount_requirements",
                to="tickets.tickettype",
            ),
        ),
    ]
