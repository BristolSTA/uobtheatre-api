from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone
from guardian.shortcuts import assign_perm

from uobtheatre.bookings.test.factories import (
    BookingFactory,
    PerformanceSeatingFactory,
    TicketFactory,
)
from uobtheatre.payments.payables import Payable
from uobtheatre.productions.test.factories import PerformanceFactory
from uobtheatre.tickets.models import TicketOffer
from uobtheatre.tickets.test.factories import (
    TicketOfferFactory,
    TicketTypeFactory,
)
from uobtheatre.users.test.factories import UserFactory


def make_offer(**kwargs):
    """An offer on a performance starting tomorrow, with plenty of capacity"""
    performance = PerformanceFactory(
        capacity=100, start=timezone.now() + timedelta(days=1)
    )
    psg = PerformanceSeatingFactory(performance=performance, capacity=100)
    return TicketOfferFactory(performance_seat_group=psg, **kwargs)


###
# Ticket Type
###


@pytest.mark.django_db
def test_ticket_type_str():
    assert str(TicketTypeFactory(name="Student")) == "Student"


@pytest.mark.django_db
def test_ticket_type_tickets():
    offer = make_offer()
    other_offer = TicketOfferFactory(ticket_type=offer.ticket_type)
    ticket_1 = TicketFactory(
        booking__performance=offer.performance, offer=offer
    )
    ticket_2 = TicketFactory(
        booking__performance=other_offer.performance, offer=other_offer
    )
    TicketFactory()

    assert set(offer.ticket_type.tickets) == {ticket_1, ticket_2}


@pytest.mark.django_db
@pytest.mark.parametrize(
    "access_code, provided, matches",
    [
        (None, None, True),
        (None, "anything", True),
        ("", None, True),
        ("Friends", None, False),
        ("Friends", "", False),
        ("Friends", "enemies", False),
        ("Friends", "friends", True),
        ("Friends", " FRIENDS ", True),
    ],
)
def test_ticket_type_access_code_matches(access_code, provided, matches):
    ticket_type = TicketTypeFactory(access_code=access_code)
    assert ticket_type.access_code_matches(provided) is matches


###
# Ticket Offer
###


@pytest.mark.django_db
def test_ticket_offer_str():
    offer = TicketOfferFactory(
        ticket_type__name="Adult",
        performance_seat_group__seat_group__name="Stalls",
    )
    assert str(offer) == "Adult - Stalls"

    offer.label = "Release 2"
    assert str(offer) == "Adult (Release 2) - Stalls"


@pytest.mark.django_db
def test_ticket_offer_performance_and_seat_group():
    offer = TicketOfferFactory()
    assert offer.performance == offer.performance_seat_group.performance
    assert offer.seat_group == offer.performance_seat_group.seat_group


@pytest.mark.django_db
def test_ticket_offer_effective_times():
    offer = make_offer()
    start = offer.performance.start

    assert offer.effective_on_sale_at is None
    assert offer.effective_off_sale_at is None

    offer.on_sale_offset_minutes = 120
    offer.off_sale_offset_minutes = 15
    assert offer.effective_on_sale_at == start - timedelta(hours=2)
    assert offer.effective_off_sale_at == start - timedelta(minutes=15)

    absolute = timezone.now()
    offer.on_sale_offset_minutes = None
    offer.off_sale_offset_minutes = None
    offer.on_sale_at = absolute
    offer.off_sale_at = absolute + timedelta(hours=1)
    assert offer.effective_on_sale_at == absolute
    assert offer.effective_off_sale_at == absolute + timedelta(hours=1)


@pytest.mark.django_db
def test_ticket_offer_offset_without_performance_start():
    offer = TicketOfferFactory(
        performance_seat_group__performance__start=None,
        on_sale_offset_minutes=60,
    )
    assert offer.effective_on_sale_at is None


@pytest.mark.django_db
def test_ticket_offer_capacity_remaining():
    offer = make_offer()
    # Uncapped offers are limited by the seat group
    assert offer.own_capacity_remaining() is None
    assert offer.capacity_remaining() == 100

    offer.capacity = 5
    offer.save()
    TicketFactory(booking__performance=offer.performance, offer=offer)
    TicketFactory(
        booking__performance=offer.performance,
        booking__status=Payable.Status.IN_PROGRESS,
        offer=offer,
    )
    # Tickets for expired draft bookings don't count
    TicketFactory(
        booking__performance=offer.performance,
        booking__status=Payable.Status.IN_PROGRESS,
        booking__expires_at=timezone.now() - timedelta(minutes=1),
        offer=offer,
    )

    assert offer.number_sold_or_reserved() == 2
    assert offer.own_capacity_remaining() == 3
    assert offer.capacity_remaining() == 3

    # The seat group can be more limiting
    psg = offer.performance_seat_group
    psg.capacity = 3
    psg.save()
    assert offer.capacity_remaining() == 1


@pytest.mark.django_db
def test_ticket_offer_own_capacity_never_negative():
    offer = make_offer(capacity=1)
    TicketFactory(booking__performance=offer.performance, offer=offer)
    TicketFactory(booking__performance=offer.performance, offer=offer)
    assert offer.own_capacity_remaining() == 0


@pytest.mark.django_db
def test_ticket_offer_on_sale_times():
    now = timezone.now()
    offer = make_offer(on_sale_at=now + timedelta(hours=1))

    assert not offer.has_opened(now)
    assert not offer.is_on_sale(now)
    assert offer.status(now) == TicketOffer.Status.UPCOMING

    later = now + timedelta(hours=2)
    assert offer.has_opened(later)
    assert offer.is_on_sale(later)
    assert offer.status(later) == TicketOffer.Status.ON_SALE

    offer.off_sale_at = now + timedelta(hours=3)
    much_later = now + timedelta(hours=4)
    assert offer.is_past_off_sale(much_later)
    assert offer.is_exhausted(much_later)
    assert not offer.is_on_sale(much_later)
    assert offer.status(much_later) == TicketOffer.Status.OFF_SALE


@pytest.mark.django_db
def test_ticket_offer_sold_out():
    offer = make_offer(capacity=1)
    assert offer.status() == TicketOffer.Status.ON_SALE
    assert not offer.is_exhausted()

    TicketFactory(booking__performance=offer.performance, offer=offer)

    assert offer.is_exhausted()
    assert not offer.is_on_sale()
    assert offer.status() == TicketOffer.Status.SOLD_OUT


@pytest.mark.django_db
def test_ticket_offer_opens_after():
    early_bird = make_offer(capacity=1)
    standard = TicketOfferFactory(
        performance_seat_group=early_bird.performance_seat_group,
        opens_after=early_bird,
    )

    assert early_bird.is_on_sale()
    assert not standard.has_opened()
    assert standard.status() == TicketOffer.Status.UPCOMING

    # Selling out the early birds opens the standard tickets
    ticket = TicketFactory(
        booking__performance=early_bird.performance, offer=early_bird
    )
    assert standard.is_on_sale()

    # If the early bird is freed up again, standard closes again
    ticket.delete()
    assert not standard.is_on_sale()

    # The early birds going off sale also opens the standard tickets
    early_bird.off_sale_at = timezone.now() - timedelta(minutes=1)
    early_bird.save()
    standard.refresh_from_db()
    assert standard.is_on_sale()


@pytest.mark.django_db
def test_ticket_offer_is_visible_to():
    offer = make_offer()
    user = UserFactory()

    assert offer.is_visible_to(user)

    # Upcoming offers are visible
    offer.on_sale_at = timezone.now() + timedelta(days=1)
    assert offer.is_visible_to(user)

    # Off sale offers are not
    offer.on_sale_at = None
    offer.off_sale_at = timezone.now() - timedelta(minutes=1)
    assert not offer.is_visible_to(user)
    offer.off_sale_at = None

    offer.ticket_type.access_code = "Code"
    assert not offer.is_visible_to(user)
    assert not offer.is_visible_to(user, "wrong")
    assert offer.is_visible_to(user, "code")
    offer.ticket_type.access_code = None

    offer.ticket_type.staff_only = True
    assert not offer.is_visible_to(user)

    # Box office users see everything
    offer.ticket_type.access_code = "Code"
    offer.off_sale_at = timezone.now() - timedelta(minutes=1)
    assign_perm("productions.boxoffice", user, offer.performance.production)
    assert offer.is_visible_to(user)


@pytest.mark.django_db
def test_ticket_offer_clean_valid():
    early_bird = make_offer()
    offer = TicketOfferFactory(
        performance_seat_group=early_bird.performance_seat_group,
        on_sale_at=timezone.now(),
        off_sale_offset_minutes=30,
        opens_after=early_bird,
    )
    offer.clean()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "kwargs, field, message",
    [
        (
            {"on_sale_at": timezone.now(), "on_sale_offset_minutes": 10},
            "on_sale_at",
            "Set either an on sale time or an offset, not both",
        ),
        (
            {"off_sale_at": timezone.now(), "off_sale_offset_minutes": 10},
            "off_sale_at",
            "Set either an off sale time or an offset, not both",
        ),
        (
            {
                "on_sale_at": timezone.now(),
                "off_sale_at": timezone.now() - timedelta(hours=1),
            },
            "off_sale_at",
            "The off sale time must be after the on sale time",
        ),
        (
            {"on_sale_offset_minutes": 10, "off_sale_offset_minutes": 60},
            "off_sale_at",
            "The off sale time must be after the on sale time",
        ),
    ],
)
def test_ticket_offer_clean_times(kwargs, field, message):
    offer = make_offer(**kwargs)
    with pytest.raises(ValidationError) as err:
        offer.clean()
    assert err.value.message_dict[field] == [message]


@pytest.mark.django_db
def test_ticket_offer_clean_opens_after_itself():
    offer = make_offer()
    offer.opens_after = offer
    with pytest.raises(ValidationError) as err:
        offer.clean()
    assert err.value.message_dict["opens_after"] == [
        "An offer cannot open after itself"
    ]


@pytest.mark.django_db
def test_ticket_offer_clean_opens_after_other_performance():
    offer = make_offer()
    offer.opens_after = TicketOfferFactory()
    with pytest.raises(ValidationError) as err:
        offer.clean()
    assert err.value.message_dict["opens_after"] == [
        "An offer can only open after another offer on the same performance"
    ]


@pytest.mark.django_db
def test_ticket_offer_clean_opens_after_loop():
    offer_1 = make_offer()
    offer_2 = TicketOfferFactory(
        performance_seat_group=offer_1.performance_seat_group,
        opens_after=offer_1,
    )
    offer_3 = TicketOfferFactory(
        performance_seat_group=offer_1.performance_seat_group,
        opens_after=offer_2,
    )
    offer_1.opens_after = offer_3
    with pytest.raises(ValidationError) as err:
        offer_1.clean()
    assert err.value.message_dict["opens_after"] == [
        "Offers cannot open after each other in a loop"
    ]


@pytest.mark.django_db
def test_ticket_offer_clean_new_offer_opens_after():
    existing = make_offer()
    offer = TicketOffer(
        ticket_type=existing.ticket_type,
        performance_seat_group=existing.performance_seat_group,
        price=100,
        opens_after=existing,
    )
    offer.clean()


@pytest.mark.django_db
def test_ticket_booked_for_new_booking_counts_towards_offer():
    offer = make_offer(capacity=2)
    booking = BookingFactory(
        performance=offer.performance, status=Payable.Status.IN_PROGRESS
    )
    TicketFactory(booking=booking, offer=offer)
    assert offer.own_capacity_remaining() == 1
