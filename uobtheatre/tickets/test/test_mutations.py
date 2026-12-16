from unittest.mock import patch

import pytest
from django.utils import timezone
from graphql_relay.node.node import to_global_id

from uobtheatre.bookings.test.factories import (
    PerformanceSeatingFactory,
    TicketFactory,
)
from uobtheatre.productions.abilities import EditProduction
from uobtheatre.productions.test.factories import (
    PerformanceFactory,
    ProductionFactory,
)
from uobtheatre.tickets.models import TicketOffer, TicketType
from uobtheatre.tickets.mutations import copy_ticket_offers
from uobtheatre.tickets.test.factories import (
    TicketOfferFactory,
    TicketTypeFactory,
)
from uobtheatre.venues.test.factories import SeatGroupFactory

ERRORS_FRAGMENT = """
    errors {
      ... on FieldError {
        message
        field
      }
      ... on NonFieldError {
        message
      }
    }
"""


def gid(node, obj):
    return to_global_id(node, obj.id)


###
# Ticket Type
###


@pytest.mark.django_db
@pytest.mark.parametrize("with_permission", [True, False])
def test_ticket_type_mutation_create(gql_client, with_permission):
    production = ProductionFactory()
    request = """
        mutation {
          ticketType(input: {
            production: "%s"
            name: "Student"
            description: "Valid student ID required"
            accessCode: ""
            maxPerUser: 2
            maxPerUserScope: "PERFORMANCE"
          }) {
            success
            ticketType {
              name
              accessCode
              maxPerUser
              maxPerUserScope
            }
          }
        }
    """ % gid("ProductionNode", production)

    with patch.object(
        EditProduction, "user_has_for", return_value=with_permission
    ) as mock:
        response = gql_client.login().execute(request)
        mock.assert_called_once_with(gql_client.user, production)

    assert response["data"]["ticketType"]["success"] is with_permission
    if with_permission:
        ticket_type = TicketType.objects.get()
        assert ticket_type.production == production
        assert ticket_type.access_code is None
        assert response["data"]["ticketType"]["ticketType"] == {
            "name": "Student",
            "accessCode": None,
            "maxPerUser": 2,
            "maxPerUserScope": "PERFORMANCE",
        }
    else:
        assert not TicketType.objects.exists()


@pytest.mark.django_db
def test_ticket_type_mutation_create_without_production(gql_client):
    response = gql_client.login().execute("""
        mutation {
          ticketType(input: { name: "Student" }) {
            success
            %s
          }
        }
    """ % ERRORS_FRAGMENT)

    assert response["data"]["ticketType"] == {
        "success": False,
        "errors": [
            {"message": "A production must be provided", "field": "production"}
        ],
    }


@pytest.mark.django_db
def test_ticket_type_mutation_update(gql_client):
    ticket_type = TicketTypeFactory(name="Adult", access_code="code")

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute("""
            mutation {
              ticketType(input: { id: "%s", name: "Grown Up", accessCode: "NEW" }) {
                success
              }
            }
        """ % gid("TicketTypeNode", ticket_type))

    assert response["data"]["ticketType"]["success"] is True
    ticket_type.refresh_from_db()
    assert ticket_type.name == "Grown Up"
    assert ticket_type.access_code == "NEW"


@pytest.mark.django_db
def test_ticket_type_mutation_cannot_move_production(gql_client):
    ticket_type = TicketTypeFactory()
    other_production = ProductionFactory()

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            """
            mutation {
              ticketType(input: { id: "%s", production: "%s" }) {
                success
                %s
              }
            }
        """
            % (
                gid("TicketTypeNode", ticket_type),
                gid("ProductionNode", other_production),
                ERRORS_FRAGMENT,
            )
        )

    assert response["data"]["ticketType"] == {
        "success": False,
        "errors": [
            {
                "message": "A ticket type cannot be moved to a different production",
                "field": "production",
            }
        ],
    }


@pytest.mark.django_db
@pytest.mark.parametrize(
    "with_permission, has_tickets, deleted",
    [(True, False, True), (False, False, False), (True, True, False)],
)
def test_delete_ticket_type_mutation(
    gql_client, with_permission, has_tickets, deleted
):
    offer = TicketOfferFactory()
    if has_tickets:
        TicketFactory(booking__performance=offer.performance, offer=offer)

    with patch.object(
        EditProduction, "user_has_for", return_value=with_permission
    ):
        response = gql_client.login().execute("""
            mutation {
              deleteTicketType(id: "%s") {
                success
              }
            }
        """ % gid("TicketTypeNode", offer.ticket_type))

    assert response["data"]["deleteTicketType"]["success"] is deleted
    assert TicketType.objects.exists() is not deleted


###
# Ticket Offer
###

OFFER_MUTATION = """
    mutation($input: TicketOfferMutationInput!) {
      ticketOffer(input: $input) {
        success
        ticketOffer {
          price
          capacity
          label
          onSaleOffsetMinutes
        }
        %s
      }
    }
""" % ERRORS_FRAGMENT


@pytest.mark.django_db
@pytest.mark.parametrize("with_permission", [True, False])
def test_ticket_offer_mutation_create(gql_client, with_permission):
    psg = PerformanceSeatingFactory()
    ticket_type = TicketTypeFactory(production=psg.performance.production)

    with patch.object(
        EditProduction, "user_has_for", return_value=with_permission
    ):
        response = gql_client.login().execute(
            OFFER_MUTATION,
            variable_values={
                "input": {
                    "ticketType": gid("TicketTypeNode", ticket_type),
                    "performanceSeatGroup": gid(
                        "PerformanceSeatGroupNode", psg
                    ),
                    "price": 400,
                    "capacity": 20,
                    "label": "Rush",
                    "onSaleOffsetMinutes": 60,
                }
            },
        )

    assert response["data"]["ticketOffer"]["success"] is with_permission
    if with_permission:
        assert response["data"]["ticketOffer"]["ticketOffer"] == {
            "price": 400,
            "capacity": 20,
            "label": "Rush",
            "onSaleOffsetMinutes": 60,
        }
    assert TicketOffer.objects.exists() is with_permission


@pytest.mark.django_db
def test_ticket_offer_mutation_create_missing_fields(gql_client):
    response = gql_client.login().execute(
        OFFER_MUTATION,
        variable_values={
            "input": {
                "ticketType": gid("TicketTypeNode", TicketTypeFactory()),
                "price": 400,
            }
        },
    )

    assert response["data"]["ticketOffer"]["success"] is False
    assert response["data"]["ticketOffer"]["errors"] == [
        {
            "message": "A ticket type and performance seat group must be provided"
        }
    ]


@pytest.mark.django_db
def test_ticket_offer_mutation_ticket_type_from_other_production(gql_client):
    psg = PerformanceSeatingFactory()

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            OFFER_MUTATION,
            variable_values={
                "input": {
                    "ticketType": gid("TicketTypeNode", TicketTypeFactory()),
                    "performanceSeatGroup": gid(
                        "PerformanceSeatGroupNode", psg
                    ),
                    "price": 400,
                }
            },
        )

    assert response["data"]["ticketOffer"]["errors"] == [
        {
            "message": "The ticket type must belong to the performance's production",
            "field": "ticketType",
        }
    ]


@pytest.mark.django_db
def test_ticket_offer_mutation_invalid_times(gql_client):
    offer = TicketOfferFactory()

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            OFFER_MUTATION,
            variable_values={
                "input": {
                    "id": gid("TicketOfferNode", offer),
                    "onSaleAt": timezone.now().isoformat(),
                    "onSaleOffsetMinutes": 60,
                }
            },
        )

    assert response["data"]["ticketOffer"]["errors"] == [
        {
            "message": "Set either an on sale time or an offset, not both",
            "field": "onSaleAt",
        }
    ]


@pytest.mark.django_db
@pytest.mark.parametrize("change", ["ticketType", "performanceSeatGroup"])
def test_ticket_offer_mutation_cannot_move_offer_with_tickets(
    gql_client, change
):
    offer = TicketOfferFactory()
    TicketFactory(booking__performance=offer.performance, offer=offer)
    new_values = {
        "ticketType": gid(
            "TicketTypeNode",
            TicketTypeFactory(production=offer.performance.production),
        ),
        "performanceSeatGroup": gid(
            "PerformanceSeatGroupNode",
            PerformanceSeatingFactory(performance=offer.performance),
        ),
    }

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            OFFER_MUTATION,
            variable_values={
                "input": {
                    "id": gid("TicketOfferNode", offer),
                    change: new_values[change],
                }
            },
        )

    assert response["data"]["ticketOffer"]["errors"] == [
        {
            "message": "The ticket type and seat group of an offer with tickets cannot be changed",
            "field": change,
        }
    ]


@pytest.mark.django_db
def test_ticket_offer_mutation_update_price_keeps_ticket_prices(gql_client):
    offer = TicketOfferFactory(price=500)
    ticket = TicketFactory(booking__performance=offer.performance, offer=offer)

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            OFFER_MUTATION,
            variable_values={
                "input": {"id": gid("TicketOfferNode", offer), "price": 800}
            },
        )

    assert response["data"]["ticketOffer"]["success"] is True
    offer.refresh_from_db()
    ticket.refresh_from_db()
    assert offer.price == 800
    assert ticket.price == 500


@pytest.mark.django_db
@pytest.mark.parametrize("with_permission", [True, False])
def test_delete_ticket_offer_mutation(gql_client, with_permission):
    offer = TicketOfferFactory()

    with patch.object(
        EditProduction, "user_has_for", return_value=with_permission
    ):
        response = gql_client.login().execute("""
            mutation {
              deleteTicketOffer(id: "%s") {
                success
              }
            }
        """ % gid("TicketOfferNode", offer))

    assert response["data"]["deleteTicketOffer"]["success"] is with_permission
    assert TicketOffer.objects.exists() is not with_permission


###
# Copy offers
###


@pytest.mark.django_db
def test_copy_ticket_offers():
    production = ProductionFactory()
    stalls, balcony, box = (
        SeatGroupFactory(name="Stalls"),
        SeatGroupFactory(name="Balcony"),
        SeatGroupFactory(name="Box"),
    )
    source = PerformanceFactory(production=production)
    target = PerformanceFactory(production=production)
    source_stalls = PerformanceSeatingFactory(
        performance=source, seat_group=stalls
    )
    source_box = PerformanceSeatingFactory(performance=source, seat_group=box)
    target_stalls = PerformanceSeatingFactory(
        performance=target, seat_group=stalls
    )
    PerformanceSeatingFactory(performance=target, seat_group=balcony)

    early_bird = TicketOfferFactory(
        performance_seat_group=source_stalls,
        price=500,
        capacity=10,
        label="Early",
        on_sale_offset_minutes=120,
    )
    TicketOfferFactory(
        performance_seat_group=source_stalls,
        ticket_type=early_bird.ticket_type,
        price=800,
        opens_after=early_bird,
    )
    # Not copied, as the target doesn't have the box
    TicketOfferFactory(performance_seat_group=source_box)

    existing = TicketOfferFactory(performance_seat_group=target_stalls)

    new_offers = copy_ticket_offers(source, target)

    assert len(new_offers) == 2
    new_early, new_standard = sorted(new_offers, key=lambda offer: offer.price)
    assert new_early.performance_seat_group == target_stalls
    assert new_early.ticket_type == early_bird.ticket_type
    assert (new_early.capacity, new_early.label) == (10, "Early")
    assert new_early.on_sale_offset_minutes == 120
    assert new_standard.opens_after == new_early

    # Existing offers are kept unless replaced
    assert TicketOffer.objects.filter(pk=existing.pk).exists()


@pytest.mark.django_db
def test_copy_ticket_offers_replace_existing():
    source_offer = TicketOfferFactory()
    target = PerformanceFactory(production=source_offer.performance.production)
    target_psg = PerformanceSeatingFactory(
        performance=target, seat_group=source_offer.seat_group
    )
    unsold = TicketOfferFactory(performance_seat_group=target_psg)
    sold = TicketOfferFactory(performance_seat_group=target_psg)
    TicketFactory(booking__performance=target, offer=sold)

    copy_ticket_offers(source_offer.performance, target, replace_existing=True)

    assert not TicketOffer.objects.filter(pk=unsold.pk).exists()
    assert TicketOffer.objects.filter(pk=sold.pk).exists()
    assert target.ticket_offers.count() == 2


COPY_MUTATION = """
    mutation($from: IdInputField!, $to: [IdInputField]!) {
      copyTicketOffers(fromPerformance: $from, toPerformances: $to) {
        success
        ticketOffers {
          price
        }
        %s
      }
    }
""" % ERRORS_FRAGMENT


@pytest.mark.django_db
@pytest.mark.parametrize("with_permission", [True, False])
def test_copy_ticket_offers_mutation(gql_client, with_permission):
    offer = TicketOfferFactory(price=650)
    targets = [
        PerformanceFactory(production=offer.performance.production)
        for _ in range(2)
    ]
    for target in targets:
        PerformanceSeatingFactory(
            performance=target, seat_group=offer.seat_group
        )

    with patch.object(
        EditProduction, "user_has_for", return_value=with_permission
    ):
        response = gql_client.login().execute(
            COPY_MUTATION,
            variable_values={
                "from": gid("PerformanceNode", offer.performance),
                # Including the source performance does nothing
                "to": [gid("PerformanceNode", perf) for perf in targets]
                + [gid("PerformanceNode", offer.performance)],
            },
        )

    assert response["data"]["copyTicketOffers"]["success"] is with_permission
    if with_permission:
        assert response["data"]["copyTicketOffers"]["ticketOffers"] == [
            {"price": 650},
            {"price": 650},
        ]
        assert TicketOffer.objects.count() == 3
    else:
        assert TicketOffer.objects.count() == 1


@pytest.mark.django_db
def test_copy_ticket_offers_mutation_other_production(gql_client):
    offer = TicketOfferFactory()

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            COPY_MUTATION,
            variable_values={
                "from": gid("PerformanceNode", offer.performance),
                "to": [gid("PerformanceNode", PerformanceFactory())],
            },
        )

    assert response["data"]["copyTicketOffers"]["errors"] == [
        {
            "message": "Ticket offers can only be copied between performances of the same production",
            "field": "toPerformances",
        }
    ]


@pytest.mark.django_db
def test_copy_ticket_offers_mutation_missing_target(gql_client):
    offer = TicketOfferFactory()

    with patch.object(EditProduction, "user_has_for", return_value=True):
        response = gql_client.login().execute(
            COPY_MUTATION,
            variable_values={
                "from": gid("PerformanceNode", offer.performance),
                "to": [to_global_id("PerformanceNode", 0)],
            },
        )

    assert response["data"]["copyTicketOffers"]["errors"] == [
        {
            "message": "One or more of the target performances could not be found",
            "field": "toPerformances",
        }
    ]
