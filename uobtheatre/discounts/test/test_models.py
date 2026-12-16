import pytest
from django.core.exceptions import ValidationError

from uobtheatre.discounts.models import Discount, DiscountRequirement
from uobtheatre.discounts.test.factories import (
    DiscountFactory,
    DiscountRequirementFactory,
)
from uobtheatre.productions.test.factories import PerformanceFactory
from uobtheatre.tickets.test.factories import TicketTypeFactory


@pytest.mark.django_db
def test_cannot_create_2_discounts_with_the_same_requirements():
    dis_1 = DiscountFactory()
    dis_2 = DiscountFactory()
    perf = PerformanceFactory()
    dis_1.performances.set([perf])
    dis_2.performances.set([perf])

    requirement_1 = DiscountRequirementFactory(discount=dis_1)

    # Assert when discount 1 has these requirements it is unique
    dis_1.validate_unique()

    DiscountRequirementFactory(
        discount=dis_2,
        ticket_type=requirement_1.ticket_type,
        number=requirement_1.number,
    )

    with pytest.raises(ValidationError):
        dis_1.validate_unique()

    # Change the performance, to make unique
    dis_1.performances.set([PerformanceFactory()])

    dis_1.validate_unique()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "num_requirements,same_performance",
    [(0, False), (1, False), (2, False), (0, True), (1, True), (2, True)],
)
def test_discount_with_requirements_and_performances(
    num_requirements, same_performance
):
    ticket_types = [TicketTypeFactory() for _ in range(num_requirements)]
    performance_1 = PerformanceFactory()
    performance_2 = PerformanceFactory()

    dis_1 = DiscountFactory()
    dis_2 = DiscountFactory()
    dis_1.performances.set([performance_1])
    dis_2.performances.set(
        [performance_1 if same_performance else performance_2]
    )

    dis_1.requirements.set(
        [
            DiscountRequirementFactory(ticket_type=ticket_type)
            for ticket_type in ticket_types
        ]
    )
    dis_2.requirements.set(
        [
            DiscountRequirement(ticket_type=ticket_type, number=1)
            for ticket_type in ticket_types
        ],
        bulk=False,
    )

    if same_performance:
        with pytest.raises(ValidationError):
            dis_2.validate_unique()
    else:
        dis_2.validate_unique()


@pytest.mark.django_db
def test_discount_without_exclusion_unique_requirement():
    DiscountFactory()
    dis_2 = DiscountFactory()

    dis_2.validate_unique()


@pytest.mark.django_db
def test_discount_get_ticket_type_map():
    discount = DiscountFactory()
    requirement_1 = DiscountRequirementFactory(discount=discount, number=2)
    requirement_2 = DiscountRequirementFactory(discount=discount, number=1)
    DiscountRequirementFactory(
        discount=discount, number=1, ticket_type=requirement_2.ticket_type
    )

    assert discount.get_ticket_type_map() == {
        requirement_1.ticket_type: 2,
        requirement_2.ticket_type: 2,
    }
