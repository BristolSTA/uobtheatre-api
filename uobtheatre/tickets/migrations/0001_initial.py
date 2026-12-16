import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("productions", "0034_production_digital_programme_link"),
    ]

    operations = [
        migrations.CreateModel(
            name="TicketType",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("name", models.CharField(max_length=255)),
                (
                    "description",
                    models.TextField(
                        blank=True,
                        help_text="Shown to buyers, e.g. eligibility requirements ('Valid student ID required').",
                        null=True,
                    ),
                ),
                ("order", models.PositiveSmallIntegerField(default=0)),
                (
                    "staff_only",
                    models.BooleanField(
                        default=False,
                        help_text="Only bookable by users with box office permission.",
                    ),
                ),
                (
                    "access_code",
                    models.CharField(
                        blank=True,
                        help_text="If set, the ticket type is only shown and bookable with this code (case-insensitive).",
                        max_length=64,
                        null=True,
                    ),
                ),
                (
                    "max_per_booking",
                    models.PositiveSmallIntegerField(blank=True, null=True),
                ),
                (
                    "max_per_user",
                    models.PositiveSmallIntegerField(blank=True, null=True),
                ),
                (
                    "max_per_user_scope",
                    models.CharField(
                        choices=[
                            ("PRODUCTION", "Production"),
                            ("PERFORMANCE", "Performance"),
                        ],
                        default="PRODUCTION",
                        max_length=20,
                    ),
                ),
                (
                    "production",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="ticket_types",
                        to="productions.production",
                    ),
                ),
            ],
            options={
                "ordering": ["order", "id"],
            },
        ),
        migrations.CreateModel(
            name="TicketOffer",
            fields=[
                (
                    "id",
                    models.AutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "label",
                    models.CharField(
                        blank=True,
                        help_text="Optional label to tell offers of the same ticket type apart, e.g. 'Release 2'.",
                        max_length=255,
                        null=True,
                    ),
                ),
                (
                    "price",
                    models.PositiveIntegerField(help_text="Price in pence"),
                ),
                (
                    "capacity",
                    models.PositiveSmallIntegerField(
                        blank=True,
                        help_text="Maximum number of tickets sold through this offer. The seat group and performance capacities still apply.",
                        null=True,
                    ),
                ),
                ("on_sale_at", models.DateTimeField(blank=True, null=True)),
                ("off_sale_at", models.DateTimeField(blank=True, null=True)),
                (
                    "on_sale_offset_minutes",
                    models.PositiveIntegerField(
                        blank=True,
                        help_text="Go on sale this many minutes before the performance starts.",
                        null=True,
                    ),
                ),
                (
                    "off_sale_offset_minutes",
                    models.PositiveIntegerField(
                        blank=True,
                        help_text="Go off sale this many minutes before the performance starts.",
                        null=True,
                    ),
                ),
                (
                    "opens_after",
                    models.ForeignKey(
                        blank=True,
                        help_text="Only goes on sale once this offer has sold out or gone off sale.",
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="followed_by",
                        to="tickets.ticketoffer",
                    ),
                ),
                (
                    "performance_seat_group",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="offers",
                        to="productions.performanceseatgroup",
                    ),
                ),
                (
                    "ticket_type",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="offers",
                        to="tickets.tickettype",
                    ),
                ),
            ],
            options={
                "ordering": ["ticket_type__order", "ticket_type_id", "id"],
            },
        ),
    ]
