from typing import Dict, List

import graphene

from uobtheatre.productions.abilities import EditProduction
from uobtheatre.productions.models import Performance
from uobtheatre.productions.mutations import authorize_productions
from uobtheatre.tickets.forms import TicketOfferForm, TicketTypeForm
from uobtheatre.tickets.models import TicketOffer, TicketType
from uobtheatre.tickets.schema import TicketOfferNode, TicketTypeNode
from uobtheatre.utils.exceptions import (
    AuthorizationException,
    GQLException,
    SafeMutation,
)
from uobtheatre.utils.schema import (
    AuthRequiredMixin,
    IdInputField,
    ModelDeletionMutation,
    SafeFormMutation,
)


class TicketTypeMutation(SafeFormMutation, AuthRequiredMixin):
    """Create or update a ticket type"""

    ticketType = graphene.Field(TicketTypeNode)  # pylint: disable=invalid-name

    @classmethod
    def authorize_request(cls, root, info, **inputs):
        new_production = cls.get_python_value(root, info, inputs, "production")
        current_instance = cls.get_object_instance(root, info, **inputs)

        if not new_production and not current_instance:
            raise AuthorizationException(
                "A production must be provided", field="production"
            )

        authorize_productions(
            current_instance.production if current_instance else None,
            new_production,
            info.context.user,
            "ticket type",
            "production",
        )

    class Meta:
        form_class = TicketTypeForm


class DeleteTicketTypeMutation(ModelDeletionMutation):
    """Delete a ticket type (only possible if it has no tickets)"""

    @classmethod
    def authorize_request(cls, root, info, **inputs):
        instance = cls.get_instance(inputs["id"])
        if not EditProduction.user_has_for(
            info.context.user, instance.production
        ):
            raise AuthorizationException

    class Meta:
        model = TicketType


class TicketOfferMutation(SafeFormMutation, AuthRequiredMixin):
    """Create or update a ticket offer"""

    ticketOffer = graphene.Field(
        TicketOfferNode
    )  # pylint: disable=invalid-name

    @classmethod
    def authorize_request(cls, root, info, **inputs):
        current_instance = cls.get_object_instance(root, info, **inputs)
        new_ticket_type = cls.get_python_value(
            root, info, inputs, "ticket_type"
        )
        new_performance_seat_group = cls.get_python_value(
            root, info, inputs, "performance_seat_group"
        )

        if not current_instance and not (
            new_ticket_type and new_performance_seat_group
        ):
            raise AuthorizationException(
                "A ticket type and performance seat group must be provided"
            )

        productions = [
            (
                current_instance.ticket_type.production
                if current_instance
                else None
            ),
            new_ticket_type.production if new_ticket_type else None,
            (
                new_performance_seat_group.performance.production
                if new_performance_seat_group
                else None
            ),
        ]
        for production in productions:
            if production and not EditProduction.user_has_for(
                info.context.user, production
            ):
                raise AuthorizationException(
                    "You do not have permission to edit this production's ticket offers"
                )

    class Meta:
        form_class = TicketOfferForm


class DeleteTicketOfferMutation(ModelDeletionMutation):
    """Delete a ticket offer (only possible if it has no tickets)"""

    @classmethod
    def authorize_request(cls, root, info, **inputs):
        instance = cls.get_instance(inputs["id"])
        if not EditProduction.user_has_for(
            info.context.user, instance.ticket_type.production
        ):
            raise AuthorizationException

    class Meta:
        model = TicketOffer


def copy_ticket_offers(
    from_performance: Performance,
    to_performance: Performance,
    replace_existing: bool = False,
) -> List[TicketOffer]:
    """Copy the ticket offers of one performance to another.

    Offers are copied to the seat group of the same SeatGroup on the target
    performance. Seat groups that the target performance does not have are
    skipped. "Opens after" links are copied between the new offers.

    Args:
        from_performance: The performance to copy the offers from.
        to_performance: The performance to copy the offers to.
        replace_existing: If true, the target's existing offers without
            tickets are deleted first.

    Returns:
        list of TicketOffer: The created offers.
    """
    if replace_existing:
        to_performance.ticket_offers.filter(tickets__isnull=True).delete()

    target_seat_groups = {
        performance_seat_group.seat_group_id: performance_seat_group
        for performance_seat_group in to_performance.performance_seat_groups.all()
    }

    new_offers: Dict[int, TicketOffer] = {}
    source_offers = list(
        from_performance.ticket_offers.select_related("performance_seat_group")
    )
    for offer in source_offers:
        target = target_seat_groups.get(
            offer.performance_seat_group.seat_group_id
        )
        if target is None:
            continue
        new_offers[offer.pk] = TicketOffer.objects.create(
            ticket_type_id=offer.ticket_type_id,
            performance_seat_group=target,
            label=offer.label,
            price=offer.price,
            capacity=offer.capacity,
            on_sale_at=offer.on_sale_at,
            off_sale_at=offer.off_sale_at,
            on_sale_offset_minutes=offer.on_sale_offset_minutes,
            off_sale_offset_minutes=offer.off_sale_offset_minutes,
        )

    for offer in source_offers:
        if offer.pk in new_offers and offer.opens_after_id in new_offers:
            new_offer = new_offers[offer.pk]
            new_offer.opens_after = new_offers[offer.opens_after_id]
            new_offer.save(update_fields=["opens_after"])

    return list(new_offers.values())


class CopyTicketOffersMutation(AuthRequiredMixin, SafeMutation):
    """Copy the ticket offers of a performance to other performances of the same production"""

    ticket_offers = graphene.List(TicketOfferNode)

    class Arguments:
        from_performance = IdInputField(required=True)
        to_performances = graphene.List(IdInputField, required=True)
        replace_existing = graphene.Boolean(default_value=False)

    @classmethod
    def authorize_request(cls, root, info, **inputs):
        source = Performance.objects.get(id=inputs["from_performance"])
        if not EditProduction.user_has_for(
            info.context.user, source.production
        ):
            raise AuthorizationException(
                "You do not have permission to edit this production's ticket offers"
            )

    @classmethod
    def resolve_mutation(
        cls, _, __, from_performance, to_performances, replace_existing=False
    ):
        source = Performance.objects.get(id=from_performance)
        targets = list(
            Performance.objects.filter(id__in=to_performances).exclude(
                id=source.id
            )
        )
        if len(targets) != len(set(to_performances) - {str(source.id)}):
            raise GQLException(
                message="One or more of the target performances could not be found",
                field="to_performances",
            )
        if any(
            target.production_id != source.production_id for target in targets
        ):
            raise GQLException(
                message="Ticket offers can only be copied between performances of the same production",
                field="to_performances",
            )

        new_offers: List[TicketOffer] = []
        for target in targets:
            new_offers += copy_ticket_offers(source, target, replace_existing)
        return cls(ticket_offers=new_offers)


class Mutation(graphene.ObjectType):
    """Mutations for ticket types and offers"""

    ticket_type = TicketTypeMutation.Field()
    delete_ticket_type = DeleteTicketTypeMutation.Field()

    ticket_offer = TicketOfferMutation.Field()
    delete_ticket_offer = DeleteTicketOfferMutation.Field()
    copy_ticket_offers = CopyTicketOffersMutation.Field()
