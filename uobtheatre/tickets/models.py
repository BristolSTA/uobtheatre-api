import datetime
from typing import TYPE_CHECKING, Optional

from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone

if TYPE_CHECKING:
    from uobtheatre.bookings.models import TicketQuerySet
    from uobtheatre.productions.models import Performance
    from uobtheatre.users.models import User


class TicketType(models.Model):
    """A kind of ticket that can be sold for a production.

    A ticket type belongs to a single production and describes *who* can buy
    it (e.g. Adult, Student, Cast Comp, Rush). The price and availability of a
    ticket type on a given performance and seat group is defined by its
    TicketOffers.

    Allows tracking sales across performances and seat groups.
    """

    class UserLimitScope(models.TextChoices):
        PRODUCTION = "PRODUCTION", "Production"
        PERFORMANCE = "PERFORMANCE", "Performance"

    production = models.ForeignKey(
        "productions.Production",
        on_delete=models.CASCADE,
        related_name="ticket_types",
    )
    name = models.CharField(max_length=255)
    description = models.TextField(
        null=True,
        blank=True,
        help_text="Shown to buyers, e.g. eligibility requirements ('Valid student ID required').",
    )
    order = models.PositiveSmallIntegerField(default=0)

    staff_only = models.BooleanField(
        default=False,
        help_text="Only bookable by users with box office permission.",
    )
    access_code = models.CharField(
        max_length=64,
        null=True,
        blank=True,
        help_text="If set, the ticket type is only shown and bookable with this code (case-insensitive).",
    )
    max_per_booking = models.PositiveSmallIntegerField(null=True, blank=True)
    max_per_user = models.PositiveSmallIntegerField(null=True, blank=True)
    max_per_user_scope = models.CharField(
        max_length=20,
        choices=UserLimitScope.choices,
        default=UserLimitScope.PRODUCTION,
    )

    class Meta:
        ordering = ["order", "id"]

    def __str__(self) -> str:
        return str(self.name)

    @property
    def tickets(self) -> "TicketQuerySet":
        """All the tickets booked with this ticket type"""
        from uobtheatre.bookings.models import Ticket

        return Ticket.objects.filter(offer__ticket_type=self)  # type: ignore

    def access_code_matches(self, access_code: Optional[str]) -> bool:
        """Whether the provided access code unlocks this ticket type.

        Ticket types without an access code are always unlocked.
        """
        if not self.access_code:
            return True
        return bool(access_code) and (
            access_code.strip().lower() == self.access_code.strip().lower()  # type: ignore
        )


class TicketOffer(models.Model):
    """A TicketType offered on a single performance seat group.

    The offer holds the price of the ticket type for that seat group and
    performance, as well as when (and how many of) it is on sale. A ticket type
    may have several offers on the same seat group, e.g. to release tickets in
    batches.
    """

    class Status(models.TextChoices):
        ON_SALE = "ON_SALE", "On Sale"
        UPCOMING = "UPCOMING", "Upcoming"
        SOLD_OUT = "SOLD_OUT", "Sold Out"
        OFF_SALE = "OFF_SALE", "Off Sale"

    ticket_type = models.ForeignKey(
        TicketType, on_delete=models.CASCADE, related_name="offers"
    )
    performance_seat_group = models.ForeignKey(
        "productions.PerformanceSeatGroup",
        on_delete=models.CASCADE,
        related_name="offers",
    )
    label = models.CharField(
        max_length=255,
        null=True,
        blank=True,
        help_text="Optional label to tell offers of the same ticket type apart, e.g. 'Release 2'.",
    )
    price = models.PositiveIntegerField(help_text="Price in pence")
    capacity = models.PositiveSmallIntegerField(
        null=True,
        blank=True,
        help_text="Maximum number of tickets sold through this offer. The seat group and performance capacities still apply.",
    )

    on_sale_at = models.DateTimeField(null=True, blank=True)
    off_sale_at = models.DateTimeField(null=True, blank=True)
    on_sale_offset_minutes = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Go on sale this many minutes before the performance starts.",
    )
    off_sale_offset_minutes = models.PositiveIntegerField(
        null=True,
        blank=True,
        help_text="Go off sale this many minutes before the performance starts.",
    )
    opens_after = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="followed_by",
        help_text="Only goes on sale once this offer has sold out or gone off sale.",
    )

    class Meta:
        ordering = ["ticket_type__order", "ticket_type_id", "id"]

    def __str__(self) -> str:
        label = f" ({self.label})" if self.label else ""
        return f"{self.ticket_type.name}{label} - {self.performance_seat_group.seat_group.name}"

    @property
    def performance(self) -> "Performance":
        return self.performance_seat_group.performance

    @property
    def seat_group(self):
        return self.performance_seat_group.seat_group

    def _offset_from_start(
        self, minutes: Optional[int]
    ) -> Optional[datetime.datetime]:
        """The time `minutes` ahead of the performance start"""
        start = self.performance.start
        if minutes is None or start is None:
            return None
        return start - datetime.timedelta(minutes=minutes)

    @property
    def effective_on_sale_at(self) -> Optional[datetime.datetime]:
        """The time the offer goes on sale, resolving any relative offset"""
        return self.on_sale_at or self._offset_from_start(
            self.on_sale_offset_minutes
        )

    @property
    def effective_off_sale_at(self) -> Optional[datetime.datetime]:
        """The time the offer goes off sale, resolving any relative offset"""
        return self.off_sale_at or self._offset_from_start(
            self.off_sale_offset_minutes
        )

    def number_sold_or_reserved(self) -> int:
        return self.tickets.sold_or_reserved().count()  # type: ignore

    def own_capacity_remaining(self) -> Optional[int]:
        """Remaining capacity of this offer alone (None if uncapped)"""
        if self.capacity is None:
            return None
        return max(0, self.capacity - self.number_sold_or_reserved())

    def capacity_remaining(self) -> int:
        """Number of tickets that can still be booked through this offer.

        This is limited by the offer's own capacity and the capacity remaining
        on the seat group and performance.
        """
        seat_group_remaining = self.performance.seat_group_capacity_remaining(
            self.seat_group
        )
        own_remaining = self.own_capacity_remaining()
        if own_remaining is None:
            return seat_group_remaining
        return min(own_remaining, seat_group_remaining)

    def is_past_off_sale(
        self, now: Optional[datetime.datetime] = None
    ) -> bool:
        off_sale_at = self.effective_off_sale_at
        return (
            off_sale_at is not None and (now or timezone.now()) >= off_sale_at
        )

    def is_exhausted(self, now: Optional[datetime.datetime] = None) -> bool:
        """Whether the offer can no longer be bought from (sold out or off sale)"""
        return self.is_past_off_sale(now) or self.capacity_remaining() == 0

    def has_opened(self, now: Optional[datetime.datetime] = None) -> bool:
        """Whether the offer's on sale time has passed and any offer it follows is exhausted"""
        on_sale_at = self.effective_on_sale_at
        if on_sale_at is not None and (now or timezone.now()) < on_sale_at:
            return False
        if self.opens_after is not None and not self.opens_after.is_exhausted(
            now
        ):
            return False
        return True

    def is_on_sale(self, now: Optional[datetime.datetime] = None) -> bool:
        return (
            self.has_opened(now)
            and not self.is_exhausted(now)
        )

    def status(self, now: Optional[datetime.datetime] = None) -> str:
        """The current status of the offer, for display to users"""
        if self.capacity_remaining() == 0:
            return self.Status.SOLD_OUT
        if self.is_past_off_sale(now):
            return self.Status.OFF_SALE
        if not self.has_opened(now):
            return self.Status.UPCOMING
        return self.Status.ON_SALE

    def is_visible_to(
        self, user: "User", access_code: Optional[str] = None
    ) -> bool:
        """Whether the offer should be shown to the user.

        Staff (users with box office permission) see every offer. Other users
        only see offers that aren't staff only, are unlocked by the access code
        (if any) and haven't gone off sale. Upcoming and sold out offers are
        still shown so users know about them.
        """
        if self.performance.has_boxoffice_permission(user):
            return True
        return (
            not self.ticket_type.staff_only
            and self.ticket_type.access_code_matches(access_code)
            and not self.is_past_off_sale()
        )

    def clean(self):
        """Validate the offer's timing and chaining"""
        errors = {}
        if self.on_sale_at and self.on_sale_offset_minutes is not None:
            errors["on_sale_at"] = (
                "Set either an on sale time or an offset, not both"
            )
        if self.off_sale_at and self.off_sale_offset_minutes is not None:
            errors["off_sale_at"] = (
                "Set either an off sale time or an offset, not both"
            )

        on_sale_at, off_sale_at = (
            self.effective_on_sale_at,
            self.effective_off_sale_at,
        )
        if on_sale_at and off_sale_at and off_sale_at <= on_sale_at:
            errors["off_sale_at"] = (
                "The off sale time must be after the on sale time"
            )

        if self.opens_after_id is not None:
            errors.update(self._validate_opens_after())

        if errors:
            raise ValidationError(errors)

    def _validate_opens_after(self) -> dict:
        """Validate the offer this offer opens after, returning any errors"""
        opens_after = self.opens_after
        if self.pk is not None and opens_after.pk == self.pk:  # type: ignore
            return {"opens_after": "An offer cannot open after itself"}
        if (
            opens_after.performance_seat_group.performance_id  # type: ignore
            != self.performance_seat_group.performance_id
        ):
            return {
                "opens_after": "An offer can only open after another offer on the same performance"
            }

        # Walk the chain to check for cycles
        seen = {self.pk}
        current = opens_after
        while current is not None:
            if current.pk in seen:
                return {
                    "opens_after": "Offers cannot open after each other in a loop"
                }
            seen.add(current.pk)
            current = current.opens_after
        return {}
