import factory
from django.utils import timezone

from uobtheatre.bookings.models import Booking, MiscCost, Ticket
from uobtheatre.payments.payables import Payable
from uobtheatre.productions.models import PerformanceSeatGroup
from uobtheatre.productions.test.factories import PerformanceFactory
from uobtheatre.users.test.factories import UserFactory
from uobtheatre.venues.models import SeatGroup
from uobtheatre.venues.test.factories import SeatGroupFactory


class PercentageMiscCostFactory(factory.django.DjangoModelFactory):
    name = factory.Faker("sentence")
    description = factory.Faker("sentence")
    percentage = factory.Faker("pyfloat", min_value=0, max_value=1)

    class Meta:
        model = MiscCost


class ValueMiscCostFactory(factory.django.DjangoModelFactory):
    name = factory.Faker("sentence")
    description = factory.Faker("sentence")
    value = factory.Faker("pyint")

    class Meta:
        model = MiscCost


class BookingFactory(factory.django.DjangoModelFactory):
    user = factory.SubFactory(UserFactory)
    creator = factory.SubFactory(UserFactory)
    performance = factory.SubFactory(PerformanceFactory)
    status = Payable.Status.PAID

    class Meta:
        model = Booking


class PerformanceSeatingFactory(factory.django.DjangoModelFactory):
    performance = factory.SubFactory(PerformanceFactory)
    capacity = factory.Faker("pyint")
    seat_group = factory.SubFactory(SeatGroupFactory)

    class Meta:
        model = PerformanceSeatGroup


class TicketFactory(factory.django.DjangoModelFactory):
    """Factory for tickets.

    The offer, seat group and price are consistent with each other and the
    booking's performance: if no offer is given, one is created on the booking's
    performance (for the seat group and ticket type, if given). If no seat
    group or price is given, they are taken from the offer.
    """

    booking = factory.SubFactory(BookingFactory)
    offer = None
    seat_group = None
    price = None

    checked_in_user = None
    checked_in_at = None

    class Meta:
        model = Ticket

    @classmethod
    def _create(cls, model_class, *args, **kwargs):
        from uobtheatre.tickets.models import TicketOffer
        from uobtheatre.tickets.test.factories import TicketOfferFactory

        booking = kwargs["booking"]
        ticket_type = kwargs.pop("ticket_type", None)
        if kwargs.get("offer") is None and kwargs.get("offer_id") is None:
            seat_group = kwargs.get("seat_group") or (
                SeatGroup.objects.get(id=kwargs["seat_group_id"])
                if kwargs.get("seat_group_id")
                else SeatGroupFactory()
            )
            performance_seat_group = PerformanceSeatGroup.objects.filter(
                performance=booking.performance, seat_group=seat_group
            ).first() or PerformanceSeatingFactory(
                performance=booking.performance, seat_group=seat_group
            )
            offer_kwargs = {"performance_seat_group": performance_seat_group}
            if ticket_type is not None:
                offer_kwargs["ticket_type"] = ticket_type
            kwargs["offer"] = TicketOfferFactory(**offer_kwargs)
        offer = kwargs.get("offer") or TicketOffer.objects.get(
            id=kwargs["offer_id"]
        )
        if (
            kwargs.get("seat_group") is None
            and kwargs.get("seat_group_id") is None
        ):
            kwargs["seat_group"] = offer.performance_seat_group.seat_group
        if kwargs.get("price") is None:
            kwargs["price"] = offer.price
        return super()._create(model_class, *args, **kwargs)

    class Params:
        set_checked_in = factory.Trait(
            checked_in_user=factory.SubFactory(UserFactory),
            checked_in_at=timezone.now(),
        )


def add_ticket_to_booking(booking, *, ticket_price=100, checked_in=False):
    """Adds a ticket of price 100 (by default) to the booking"""
    from uobtheatre.tickets.test.factories import TicketOfferFactory

    offer = TicketOfferFactory(
        performance_seat_group__performance=booking.performance,
        price=ticket_price,
    )
    return TicketFactory(
        booking=booking,
        offer=offer,
        seat_group=offer.performance_seat_group.seat_group,
        set_checked_in=checked_in,
    )
