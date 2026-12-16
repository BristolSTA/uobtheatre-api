from typing import TYPE_CHECKING, Dict, List, Tuple

from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models

from uobtheatre.productions.models import Performance
from uobtheatre.venues.models import SeatGroup

if TYPE_CHECKING:
    from uobtheatre.tickets.models import TicketType


def get_ticket_type_map(
    requirements: List["DiscountRequirement"],
) -> Dict["TicketType", int]:
    """Get map of number of ticket types for list discount requirements.

    Given a list of DiscountRequirements return a dict with the number of each
    ticket type required.

    Args:
        requirements (:obj:`list` of :obj:`DiscountRequirement`): The list of
            DiscountRequiments which should be counted.

    Returns:
        (dict of TicketType: int): The number of each TicketType required for
            given list of DiscountRequirements.
    """
    ticket_type_requirements: Dict["TicketType", int] = {}
    for requirement in requirements:
        ticket_type_requirements[requirement.ticket_type] = (
            ticket_type_requirements.get(requirement.ticket_type, 0)
            + requirement.number
        )
    return ticket_type_requirements


class Discount(models.Model):
    """A group discount which can be applied to a bookings.

    A discount is only applied to a booking if all of the following are true:
    - The booking is for a performance which the discount applies to (Discount.performances)
    - The booking meets all the discount requirements (list of Discount.requirements)

    Discounts apply a percentage discount to the price of the tickets they cover.

    For example, a booking of:
    - 3x adult tickets
    - 2x child tickets
    - 1x student ticket

    With a 'family' discount of 50% off:
    - 2x adult tickets
    - 2x child tickets

    Would result in a booking priced at:
    - 1x adult ticket at full price
    - 2x adult tickets at 50% price
    - 2x child tickets at 50% price
    - 1x student ticket at full price

    Multiple discounts can be applied to a booking,
    but each ticket can only be used in a single discount.
    The best discount combination is selected for the booking.
    """

    name = models.CharField(max_length=255, null=True)
    percentage = models.FloatField(
        validators=[MaxValueValidator(1), MinValueValidator(0)]
    )
    performances = models.ManyToManyField(
        Performance,
        blank=True,
        related_name="discounts",
    )
    seat_group = models.ForeignKey(
        SeatGroup, on_delete=models.CASCADE, null=True, blank=True
    )

    def validate_unique(self, *args, **kwargs):
        """Check if another booking with same requirements exists

        Extend validate_unique to ensure only 1 discount with the same set of
        requirements can be created.

        Raises:
            ValidationError: If a discount with the same requirements exists.
        """
        # Can't compare this to something if it's not saved
        super().save()

        super().validate_unique(*args, **kwargs)

        discounts = (
            self.__class__._default_manager.all()  # pylint: disable=protected-access
        )
        if not self._state.adding and self.pk is not None:  # pragma: no cover
            # Pytest does make it in here during testing, but for some reason it doesn't notice this
            discounts = discounts.exclude(pk=self.pk)

        discounts_with_same_requirements = [
            discount
            for discount in discounts
            if discount.get_ticket_type_map() == self.get_ticket_type_map()
            and (
                self.pk
                and len(self.performances.all()) > 0
                and len(discount.performances.all() & self.performances.all())
                > 0
            )
        ]

        discounts_with_same_requirements_names = [
            discount.name
            for discount in discounts_with_same_requirements
            if discount.name
        ]

        if len(discounts_with_same_requirements) != 0:
            raise ValidationError(
                f"Discount with given requirements already exists ({','.join(discounts_with_same_requirements_names)})"
            )

    def get_ticket_type_map(
        self,
    ) -> Dict["TicketType", int]:
        """Get number of each ticket type required for this discount.

        Returns:
            (dict of TicketType: int): The number of each TicketType required
                by the discount.
        """
        return get_ticket_type_map(list(self.requirements.all()))

    def __str__(self) -> str:
        return f"{self.percentage * 100}% off for {self.name}"


class DiscountRequirement(models.Model):
    """A single requirement for a discount.

    A discount requirement only maps to a single ticket type. For a discount
    to require multiple ticket types, it must have multiple requirements.
    
    If multiple requirements are set, they must all be met.

    For example:
        - 2x adult
        - 1x student
    are both valid discount requirements.

    Note:
        Each ticket can only be used in a single discount.
    """

    number = models.PositiveSmallIntegerField()
    discount = models.ForeignKey(
        Discount, on_delete=models.CASCADE, related_name="requirements"
    )
    ticket_type = models.ForeignKey(
        "tickets.TicketType",
        on_delete=models.CASCADE,
        related_name="discount_requirements",
    )


class DiscountCombination:
    """A wrapper for a list of discounts

    When discounts are applied to a booking, the best discount combination is
    selected (set of discounts). A discount combination is simply a list of
    discounts.
    """

    def __init__(self, discount_combination: Tuple[Discount, ...]):
        self.discount_combination = discount_combination

    def __eq__(self, obj) -> bool:
        return (
            isinstance(obj, DiscountCombination)
            and obj.discount_combination == self.discount_combination
        )

    def get_requirements(self) -> List[DiscountRequirement]:
        """Get the requirments for all the discounts

        Returns:
            (list of DiscountRequirement): The list of requirements for all the
                discounts in the discount combination.
        """
        return [
            requirement
            for discount in self.discount_combination
            for requirement in discount.requirements.all()
        ]

    def get_ticket_type_map(self) -> Dict["TicketType", int]:
        """Get map of number of each ticket type required for this discount combination

        Returns:
            (dict of TicketType: int): The number of each TicketType required
                by this DiscountCombination.
        """
        return get_ticket_type_map(self.get_requirements())
