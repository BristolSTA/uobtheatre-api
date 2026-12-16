"""Convert concession type pricing into ticket types and offers.

Before this migration a ticket's price was computed as the performance seat
group's price, less the percentage of the performance's "single discount"
(a discount with one requirement of one ticket) for the ticket's concession
type. This migration:

1. Creates a TicketType per production for each concession type used by the
   single discounts of the production's performances.
2. Creates a TicketOffer for each performance seat group and single discount
   of its performance, priced as before: ceil((1 - percentage) * price).
3. Sets each existing ticket's offer, and its price to the price it was sold
   at. Tickets with no matching offer (e.g. the single discount has since been
   removed) get an offer at the seat group's full price, which is off sale so
   it cannot be booked again.
4. Moves group discount requirements onto the production's ticket types,
   splitting discounts that span several productions.
5. Deletes the single discounts, which are replaced by the offers.
"""

import math

from django.db import migrations
from django.utils import timezone


def is_single_discount(discount) -> bool:  # pragma: no cover
    return (
        sum(requirement.number for requirement in discount.requirements.all())
        == 1
    )


def convert_concessions_to_ticket_types(
    apps, schema_editor
):  # pragma: no cover # pylint: disable=too-many-locals,too-many-branches,too-many-statements
    Discount = apps.get_model("discounts", "Discount")
    DiscountRequirement = apps.get_model("discounts", "DiscountRequirement")
    Performance = apps.get_model("productions", "Performance")
    PerformanceSeatGroup = apps.get_model(
        "productions", "PerformanceSeatGroup"
    )
    Ticket = apps.get_model("bookings", "Ticket")
    TicketType = apps.get_model("tickets", "TicketType")
    TicketOffer = apps.get_model("tickets", "TicketOffer")

    now = timezone.now()
    ticket_types = {}  # (production_id, concession_type_id) -> TicketType

    def get_ticket_type(production_id, concession_type):
        key = (production_id, concession_type.id)
        if key not in ticket_types:
            ticket_types[key] = TicketType.objects.create(
                production_id=production_id,
                name=concession_type.name,
                description=concession_type.description,
                order=concession_type.id,
            )
        return ticket_types[key]

    # 1 & 2. Ticket types and offers from single discounts
    offers = (
        {}
    )  # (performance_seat_group_id, concession_type_id) -> TicketOffer
    for performance in Performance.objects.prefetch_related(
        "performance_seat_groups",
        "discounts__requirements__concession_type",
    ):
        # Matches Performance.single_discounts_map: later discounts win
        single_discounts = {}
        for discount in performance.discounts.all():
            if is_single_discount(discount):
                requirement = min(
                    discount.requirements.all(), key=lambda req: req.pk
                )
                single_discounts[requirement.concession_type] = (
                    discount.percentage
                )

        for (
            performance_seat_group
        ) in performance.performance_seat_groups.all():
            for concession_type, percentage in single_discounts.items():
                offers[(performance_seat_group.id, concession_type.id)] = (
                    TicketOffer.objects.create(
                        ticket_type=get_ticket_type(
                            performance.production_id, concession_type
                        ),
                        performance_seat_group=performance_seat_group,
                        price=math.ceil(
                            (1 - percentage) * performance_seat_group.price
                        ),
                    )
                )

    # 3. Existing tickets
    performance_seat_groups = {}  # (performance_id, seat_group_id) -> PSG

    def get_performance_seat_group(performance_id, seat_group_id):
        key = (performance_id, seat_group_id)
        if key not in performance_seat_groups:
            performance_seat_group = PerformanceSeatGroup.objects.filter(
                performance_id=performance_id, seat_group_id=seat_group_id
            ).first()
            if performance_seat_group is None:
                # The seat group was removed from the performance after the
                # ticket was sold. Re-add it with no capacity to keep history.
                performance_seat_group = PerformanceSeatGroup.objects.create(
                    performance_id=performance_id,
                    seat_group_id=seat_group_id,
                    price=0,
                    capacity=0,
                )
            performance_seat_groups[key] = performance_seat_group
        return performance_seat_groups[key]

    tickets_to_update = []
    for ticket in Ticket.objects.select_related(
        "booking__performance", "concession_type"
    ).iterator(chunk_size=2000):
        performance = ticket.booking.performance
        performance_seat_group = get_performance_seat_group(
            performance.id, ticket.seat_group_id
        )
        key = (performance_seat_group.id, ticket.concession_type_id)
        if key not in offers:
            offers[key] = TicketOffer.objects.create(
                ticket_type=get_ticket_type(
                    performance.production_id, ticket.concession_type
                ),
                performance_seat_group=performance_seat_group,
                label="Legacy",
                price=performance_seat_group.price,
                off_sale_at=now,
            )
        ticket.offer = offers[key]
        ticket.price = offers[key].price
        tickets_to_update.append(ticket)
    Ticket.objects.bulk_update(
        tickets_to_update, ["offer", "price"], batch_size=1000
    )

    # 4. Group discounts
    for discount in Discount.objects.prefetch_related(
        "requirements__concession_type", "performances"
    ):
        if is_single_discount(discount):
            continue

        performances_by_production = {}
        for performance in discount.performances.all():
            performances_by_production.setdefault(
                performance.production_id, []
            ).append(performance)

        if not performances_by_production:
            # Not used by any performance, so cannot be mapped to a production
            discount.delete()
            continue

        requirements = list(discount.requirements.all())
        production_ids = sorted(performances_by_production)

        # The original discount keeps the first production's performances
        first_production_id = production_ids[0]
        discount.performances.set(
            performances_by_production[first_production_id]
        )
        for requirement in requirements:
            requirement.ticket_type = get_ticket_type(
                first_production_id, requirement.concession_type
            )
            requirement.save(update_fields=["ticket_type"])

        # Other productions get a copy of the discount
        for production_id in production_ids[1:]:
            new_discount = Discount.objects.create(
                name=discount.name,
                percentage=discount.percentage,
                seat_group_id=discount.seat_group_id,
            )
            new_discount.performances.set(
                performances_by_production[production_id]
            )
            for requirement in requirements:
                DiscountRequirement.objects.create(
                    discount=new_discount,
                    number=requirement.number,
                    concession_type=requirement.concession_type,
                    ticket_type=get_ticket_type(
                        production_id, requirement.concession_type
                    ),
                )

    # 5. Single discounts are replaced by offers
    Discount.objects.filter(
        id__in=[
            discount.id
            for discount in Discount.objects.prefetch_related("requirements")
            if is_single_discount(discount)
        ]
    ).delete()

    # Ticket types are ordered as concessions were (by id), renumbered from 0
    production_ticket_types = {}
    for ticket_type in ticket_types.values():
        production_ticket_types.setdefault(
            ticket_type.production_id, []
        ).append(ticket_type)
    for production_types in production_ticket_types.values():
        for index, ticket_type in enumerate(
            sorted(production_types, key=lambda ticket_type: ticket_type.order)
        ):
            ticket_type.order = index
            ticket_type.save(update_fields=["order"])

    # Any requirement left without a ticket type belongs to a discount with no
    # valid mapping
    DiscountRequirement.objects.filter(ticket_type__isnull=True).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("tickets", "0001_initial"),
        ("bookings", "0012_ticket_offer_price"),
        ("discounts", "0006_discountrequirement_ticket_type"),
        ("productions", "0034_production_digital_programme_link"),
    ]

    operations = [
        migrations.RunPython(convert_concessions_to_ticket_types),
    ]
