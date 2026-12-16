from datetime import timedelta

import pytest
from django.utils import timezone
from graphql_relay.node.node import to_global_id
from guardian.shortcuts import assign_perm

from uobtheatre.bookings.test.factories import (
    BookingFactory,
    PerformanceSeatingFactory,
    TicketFactory,
)
from uobtheatre.payments.payables import Payable
from uobtheatre.productions.models import Production
from uobtheatre.productions.test.factories import (
    PerformanceFactory,
    ProductionFactory,
)
from uobtheatre.tickets.test.factories import (
    TicketOfferFactory,
    TicketTypeFactory,
)

TICKET_TYPES_QUERY = """
    query($slug: String!) {
      production(slug: $slug) {
        ticketTypes {
          id
          name
          description
          order
          staffOnly
          hasAccessCode
          accessCode
          maxPerBooking
          maxPerUser
          maxPerUserScope
          numberSold
        }
      }
    }
"""


@pytest.mark.django_db
@pytest.mark.parametrize(
    "permission, sees_all",
    [
        (None, False),
        ("view_production", True),
        ("boxoffice", True),
    ],
)
def test_production_ticket_types(gql_client, permission, sees_all):
    production = ProductionFactory()
    public = TicketTypeFactory(
        production=production,
        name="Adult",
        description="Over 18",
        order=0,
        max_per_booking=6,
    )
    presale = TicketTypeFactory(
        production=production,
        name="Presale",
        access_code="secret",
        order=1,
        max_per_user=2,
        max_per_user_scope="PERFORMANCE",
    )
    staff_only = TicketTypeFactory(
        production=production, name="Comp", staff_only=True, order=2
    )
    TicketTypeFactory()  # Another production

    offer = TicketOfferFactory(
        performance_seat_group__performance__production=production,
        ticket_type=public,
    )
    TicketFactory(booking__performance=offer.performance, offer=offer)
    TicketFactory(
        booking__performance=offer.performance,
        booking__status=Payable.Status.IN_PROGRESS,
        offer=offer,
    )

    gql_client.login()
    if permission:
        assign_perm(f"productions.{permission}", gql_client.user, production)

    response = gql_client.execute(
        TICKET_TYPES_QUERY, variable_values={"slug": production.slug}
    )

    can_view_production = permission == "view_production"
    expected = [
        {
            "id": to_global_id("TicketTypeNode", public.id),
            "name": "Adult",
            "description": "Over 18",
            "order": 0,
            "staffOnly": False,
            "hasAccessCode": False,
            "accessCode": None,
            "maxPerBooking": 6,
            "maxPerUser": None,
            "maxPerUserScope": "PRODUCTION",
            "numberSold": 1 if can_view_production else None,
        }
    ]
    if sees_all:
        expected += [
            {
                "id": to_global_id("TicketTypeNode", presale.id),
                "name": "Presale",
                "description": presale.description,
                "order": 1,
                "staffOnly": False,
                "hasAccessCode": True,
                "accessCode": "secret",
                "maxPerBooking": None,
                "maxPerUser": 2,
                "maxPerUserScope": "PERFORMANCE",
                "numberSold": 0 if can_view_production else None,
            },
            {
                "id": to_global_id("TicketTypeNode", staff_only.id),
                "name": "Comp",
                "description": staff_only.description,
                "order": 2,
                "staffOnly": True,
                "hasAccessCode": False,
                "accessCode": None,
                "maxPerBooking": None,
                "maxPerUser": None,
                "maxPerUserScope": "PRODUCTION",
                "numberSold": 0 if can_view_production else None,
            },
        ]

    assert response["data"]["production"]["ticketTypes"] == expected


@pytest.mark.django_db
def test_ticket_offer_node(gql_client):
    performance = PerformanceFactory(
        capacity=100, start=timezone.now() + timedelta(days=1)
    )
    psg = PerformanceSeatingFactory(performance=performance, capacity=100)
    early_bird = TicketOfferFactory(
        performance_seat_group=psg, capacity=10, price=500, label="Release 1"
    )
    standard = TicketOfferFactory(
        performance_seat_group=psg,
        price=900,
        opens_after=early_bird,
        on_sale_offset_minutes=60 * 24 * 7,
        off_sale_offset_minutes=30,
    )
    TicketFactory(booking__performance=performance, offer=early_bird)

    query = """
        query($id: ID!) {
          performance(id: $id) {
            ticketOptions {
              offers {
              id
              label
              price
              capacity
              capacityRemaining
              isOnSale
              status
              onSaleAt
              offSaleAt
              onSaleOffsetMinutes
              offSaleOffsetMinutes
              effectiveOnSaleAt
              effectiveOffSaleAt
              numberSold
              opensAfter {
                id
              }
              ticketType {
                id
              }
              performanceSeatGroup {
                id
              }
              }
            }
          }
        }
    """
    variables = {"id": to_global_id("PerformanceNode", performance.id)}

    response = gql_client.execute(query, variable_values=variables)
    offers = response["data"]["performance"]["ticketOptions"][0]["offers"]
    assert offers[0] == {
        "id": to_global_id("TicketOfferNode", early_bird.id),
        "label": "Release 1",
        "price": 500,
        "capacity": 10,
        "capacityRemaining": 9,
        "isOnSale": True,
        "status": "ON_SALE",
        "onSaleAt": None,
        "offSaleAt": None,
        "onSaleOffsetMinutes": None,
        "offSaleOffsetMinutes": None,
        "effectiveOnSaleAt": None,
        "effectiveOffSaleAt": None,
        "numberSold": None,
        "opensAfter": None,
        "ticketType": {
            "id": to_global_id("TicketTypeNode", early_bird.ticket_type.id)
        },
        "performanceSeatGroup": {
            "id": to_global_id("PerformanceSeatGroupNode", psg.id)
        },
    }

    gql_client.login()
    assign_perm(
        "productions.view_production",
        gql_client.user,
        performance.production,
    )
    response = gql_client.execute(query, variable_values=variables)
    offers = response["data"]["performance"]["ticketOptions"][0]["offers"]
    assert offers[0]["numberSold"] == 1
    node = offers[1]
    assert node["id"] == to_global_id("TicketOfferNode", standard.id)
    assert node["status"] == "UPCOMING"
    assert node["isOnSale"] is False
    assert node["numberSold"] == 0
    assert node["opensAfter"] == {
        "id": to_global_id("TicketOfferNode", early_bird.id)
    }
    assert (
        node["effectiveOnSaleAt"]
        == (performance.start - timedelta(days=7)).isoformat()
    )
    assert (
        node["effectiveOffSaleAt"]
        == (performance.start - timedelta(minutes=30)).isoformat()
    )


@pytest.mark.django_db
def test_ticket_type_offers(gql_client):
    production = ProductionFactory()
    ticket_type = TicketTypeFactory(production=production)
    offer_1 = TicketOfferFactory(
        ticket_type=ticket_type,
        performance_seat_group__performance__production=production,
    )
    offer_2 = TicketOfferFactory(
        ticket_type=ticket_type,
        performance_seat_group__performance__production=production,
        opens_after=None,
    )

    response = gql_client.execute(
        """
        query($slug: String!) {
          production(slug: $slug) {
            ticketTypes {
              offers {
                id
                ticketType {
                  id
                }
              }
            }
          }
        }
        """,
        variable_values={"slug": production.slug},
    )

    assert response["data"]["production"]["ticketTypes"] == [
        {
            "offers": [
                {
                    "id": to_global_id("TicketOfferNode", offer.id),
                    "ticketType": {
                        "id": to_global_id("TicketTypeNode", ticket_type.id)
                    },
                }
                for offer in [offer_1, offer_2]
            ]
        }
    ]


@pytest.mark.django_db
def test_ticket_holder_sees_staff_only_offer(gql_client):
    """A user can always see the offer and type of their own tickets"""
    gql_client.login()
    offer = TicketOfferFactory(ticket_type__staff_only=True)
    booking = BookingFactory(
        user=gql_client.user, performance=offer.performance
    )
    ticket = TicketFactory(booking=booking, offer=offer)

    response = gql_client.execute("""
        {
          me {
            bookings {
              edges {
                node {
                  tickets {
                    price
                    offer {
                      id
                    }
                    ticketType {
                      name
                    }
                  }
                }
              }
            }
          }
        }
    """)

    assert response["data"]["me"]["bookings"]["edges"][0]["node"][
        "tickets"
    ] == [
        {
            "price": ticket.price,
            "offer": {"id": to_global_id("TicketOfferNode", offer.id)},
            "ticketType": {"name": offer.ticket_type.name},
        }
    ]
