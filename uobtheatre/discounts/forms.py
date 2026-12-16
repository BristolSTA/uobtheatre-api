from uobtheatre.discounts.models import Discount, DiscountRequirement
from uobtheatre.utils.forms import MutationForm, ValidationError


class DiscountForm(MutationForm):
    """Discount mutation form"""

    class Meta:
        model = Discount
        fields = (
            "percentage",
            "performances",
            "seat_group",
        )

    def clean_performances(self):
        """Validate the performances"""
        performances = self.cleaned_data["performances"]

        if not performances:
            raise ValidationError("Please select at least one performance")

        return performances


class DiscountRequirementForm(MutationForm):
    """Discount requirement mutation form"""

    class Meta:
        model = DiscountRequirement
        fields = (
            "number",
            "discount",
            "ticket_type",
        )

    def clean(self):
        """Check the ticket type belongs to the discount's performances' production"""
        cleaned_data = super().clean() or {}
        discount = cleaned_data.get("discount") or (
            self.instance.discount if self.instance.discount_id else None
        )
        ticket_type = cleaned_data.get("ticket_type")
        if (
            discount
            and ticket_type
            and discount.performances.exclude(
                production_id=ticket_type.production_id
            ).exists()
        ):
            raise ValidationError(
                {
                    "ticket_type": "The ticket type must belong to the production of the discount's performances"
                }
            )
        return cleaned_data
