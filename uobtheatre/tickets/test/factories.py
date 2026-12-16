import factory

from uobtheatre.tickets.models import TicketOffer, TicketType


class TicketTypeFactory(factory.django.DjangoModelFactory):
    production = factory.SubFactory(
        "uobtheatre.productions.test.factories.ProductionFactory"
    )
    name = factory.Faker("word")
    description = factory.Faker("sentence")

    class Meta:
        model = TicketType


class TicketOfferFactory(factory.django.DjangoModelFactory):
    performance_seat_group = factory.SubFactory(
        "uobtheatre.bookings.test.factories.PerformanceSeatingFactory"
    )
    ticket_type = factory.SubFactory(
        TicketTypeFactory,
        production=factory.SelfAttribute(
            "..performance_seat_group.performance.production"
        ),
    )
    price = factory.Faker("pyint", min_value=0, max_value=5000)

    class Meta:
        model = TicketOffer
