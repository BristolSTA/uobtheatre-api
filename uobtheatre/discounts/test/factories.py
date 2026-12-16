import factory

from uobtheatre.discounts.models import Discount, DiscountRequirement


class DiscountFactory(factory.django.DjangoModelFactory):
    name = factory.Faker("sentence", nb_words=2)
    percentage = 0.2

    class Meta:
        model = Discount


class DiscountRequirementFactory(factory.django.DjangoModelFactory):
    number = 1
    ticket_type = factory.SubFactory(
        "uobtheatre.tickets.test.factories.TicketTypeFactory"
    )
    discount = factory.SubFactory(
        "uobtheatre.discounts.test.factories.DiscountFactory"
    )

    class Meta:
        model = DiscountRequirement
