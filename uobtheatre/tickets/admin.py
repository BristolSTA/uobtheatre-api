from django.contrib import admin

from uobtheatre.tickets.models import TicketOffer, TicketType


class TicketOfferInline(admin.TabularInline):
    model = TicketOffer
    extra = 0
    raw_id_fields = ("performance_seat_group", "opens_after")


@admin.register(TicketType)
class TicketTypeAdmin(admin.ModelAdmin):
    """Admin for ticket types, with their offers inline"""

    list_display = ("name", "production", "staff_only", "order")
    list_filter = ("staff_only",)
    search_fields = ("name", "production__name")
    raw_id_fields = ("production",)
    inlines = [TicketOfferInline]


@admin.register(TicketOffer)
class TicketOfferAdmin(admin.ModelAdmin):
    """Admin for ticket offers"""

    list_display = (
        "__str__",
        "price",
        "capacity",
        "on_sale_at",
        "off_sale_at",
    )
    search_fields = ("ticket_type__name", "ticket_type__production__name")
    raw_id_fields = ("ticket_type", "performance_seat_group", "opens_after")
