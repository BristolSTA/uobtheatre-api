import graphene
from django.db.models import Q
from graphene import relay
from graphene_django import DjangoListField, DjangoObjectType
from guardian.shortcuts import get_objects_for_user

from uobtheatre.productions.models import Performance, Production
from uobtheatre.tickets.models import TicketOffer, TicketType

TicketTypeUserLimitScopeSchema = graphene.Enum.from_enum(
    TicketType.UserLimitScope, name="TicketTypeUserLimitScope"
)
TicketOfferStatusSchema = graphene.Enum.from_enum(
    TicketOffer.Status, name="TicketOfferStatus"
)


def can_manage_tickets(user, production: Production) -> bool:
    """Whether the user can see all of a production's ticket types and offers"""
    return user.has_perm("productions.view_production", production) or (
        user.has_perm("productions.boxoffice", production)
    )


def visible_ticket_types_q(user, prefix: str = "") -> Q:
    """Filter for ticket types the user can see.

    Ticket types which are staff only or need an access code are only listed
    for users who can manage the production's tickets.
    """
    managed_productions = get_objects_for_user(
        user,
        ["productions.view_production", "productions.boxoffice"],
        Production,
        any_perm=True,
        accept_global_perms=True,
        with_superuser=True,
    )
    return (
        Q(**{f"{prefix}staff_only": False})
        & Q(**{f"{prefix}access_code__isnull": True})
    ) | Q(**{f"{prefix}production__in": managed_productions})


class TicketTypeNode(DjangoObjectType):
    offers = DjangoListField("uobtheatre.tickets.schema.TicketOfferNode")
    max_per_user_scope = graphene.Field(
        TicketTypeUserLimitScopeSchema, required=True
    )
    has_access_code = graphene.Boolean(required=True)
    access_code = graphene.String()
    number_sold = graphene.Int()

    def resolve_has_access_code(self, info):
        return bool(self.access_code)

    def resolve_access_code(self, info):
        if not can_manage_tickets(info.context.user, self.production):
            return None
        return self.access_code

    def resolve_number_sold(self, info):
        if not info.context.user.has_perm(
            "productions.view_production", self.production
        ):
            return None
        return self.tickets.sold().count()

    @classmethod
    def get_queryset(cls, queryset, info):
        user = info.context.user
        return queryset.filter(
            production__in=Production.objects.user_can_see(user)  # type: ignore
        ).filter(visible_ticket_types_q(user))

    class Meta:
        model = TicketType
        interfaces = (relay.Node,)
        fields = (
            "id",
            "production",
            "name",
            "description",
            "order",
            "staff_only",
            "max_per_booking",
            "max_per_user",
            "max_per_user_scope",
            "offers",
        )


class TicketOfferNode(DjangoObjectType):
    effective_on_sale_at = graphene.DateTime()
    effective_off_sale_at = graphene.DateTime()
    capacity_remaining = graphene.Int(required=True)
    is_on_sale = graphene.Boolean(required=True)
    status = graphene.Field(TicketOfferStatusSchema, required=True)
    number_sold = graphene.Int()

    def resolve_capacity_remaining(self, info):
        return self.capacity_remaining()

    def resolve_is_on_sale(self, info):
        return self.is_on_sale()

    def resolve_status(self, info):
        return self.status()

    def resolve_number_sold(self, info):
        if not info.context.user.has_perm(
            "productions.view_production", self.performance.production
        ):
            return None
        return self.tickets.sold().count()

    @classmethod
    def get_queryset(cls, queryset, info):
        user = info.context.user
        return queryset.filter(
            performance_seat_group__performance__in=Performance.objects.user_can_see(  # type: ignore
                user
            )
        ).filter(visible_ticket_types_q(user, "ticket_type__"))

    class Meta:
        model = TicketOffer
        interfaces = (relay.Node,)
        fields = (
            "id",
            "ticket_type",
            "performance_seat_group",
            "label",
            "price",
            "capacity",
            "on_sale_at",
            "off_sale_at",
            "on_sale_offset_minutes",
            "off_sale_offset_minutes",
            "opens_after",
        )
