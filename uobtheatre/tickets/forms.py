from uobtheatre.tickets.models import TicketOffer, TicketType
from uobtheatre.utils.forms import MutationForm, ValidationError


class TicketTypeForm(MutationForm):
    """Form for creating/updating a ticket type"""

    class Meta:
        model = TicketType
        fields = (
            "production",
            "name",
            "description",
            "order",
            "staff_only",
            "access_code",
            "max_per_booking",
            "max_per_user",
            "max_per_user_scope",
        )

    def clean_access_code(self):
        """Store an empty access code as no access code"""
        return self.cleaned_data.get("access_code") or None

    def clean_production(self):
        """Prevent moving a ticket type to another production"""
        production = self.cleaned_data.get("production")
        if (
            self.instance.pk
            and production
            and production.pk != self.instance.production_id
        ):
            raise ValidationError(
                "A ticket type cannot be moved to a different production"
            )
        return production


class TicketOfferForm(MutationForm):
    """Form for creating/updating a ticket offer"""

    class Meta:
        model = TicketOffer
        fields = (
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

    def clean(self):
        cleaned_data = super().clean() or {}
        ticket_type = cleaned_data.get("ticket_type")
        performance_seat_group = cleaned_data.get("performance_seat_group")

        if self.instance.pk and self.instance.tickets.exists():
            moved_fields = [
                field
                for field, value in (
                    ("ticket_type", ticket_type),
                    ("performance_seat_group", performance_seat_group),
                )
                if value and value.pk != getattr(self.instance, f"{field}_id")
            ]
            if moved_fields:
                raise ValidationError(
                    {
                        moved_fields[
                            0
                        ]: "The ticket type and seat group of an offer with tickets cannot be changed"
                    }
                )

        if (
            ticket_type
            and performance_seat_group
            and ticket_type.production_id
            != performance_seat_group.performance.production_id
        ):
            raise ValidationError(
                {
                    "ticket_type": "The ticket type must belong to the performance's production"
                }
            )
        return cleaned_data
