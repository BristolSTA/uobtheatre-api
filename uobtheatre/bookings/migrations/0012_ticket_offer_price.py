import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    """Add the offer and price to tickets (nullable until existing tickets are converted)"""

    dependencies = [
        ("bookings", "0011_rename_checked_in_by_ticket_checked_in_user"),
        ("tickets", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="ticket",
            name="offer",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.RESTRICT,
                related_name="tickets",
                to="tickets.ticketoffer",
            ),
        ),
        migrations.AddField(
            model_name="ticket",
            name="price",
            field=models.PositiveIntegerField(
                null=True,
                help_text="Price of the ticket in pence, set from the offer when the ticket is booked.",
            ),
        ),
    ]
