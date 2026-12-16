import django_filters
import graphene
from django.db.models.query_utils import Q
from graphene import relay
from graphene_django import DjangoListField
from graphene_django.filter import DjangoFilterConnectionField

from uobtheatre.productions.models import (
    CastMember,
    ContentWarning,
    CrewMember,
    CrewRole,
    Performance,
    PerformanceSeatGroup,
    Production,
    ProductionContentWarning,
    ProductionTeamMember,
    RelaxedCategory,
)
from uobtheatre.users.abilities import PermissionsMixin
from uobtheatre.utils.filters import FilterSet
from uobtheatre.utils.schema import (
    AssignedUsersMixin,
    DjangoObjectType,
    IdInputField,
    UserPermissionFilterMixin,
)

ProductionStatusSchema = graphene.Enum.from_enum(Production.Status)


class CrewRoleNode(DjangoObjectType):
    class Meta:
        model = CrewRole
        interfaces = (relay.Node,)
        fields = "__all__"


class CastMemberNode(DjangoObjectType):
    class Meta:
        model = CastMember
        interfaces = (relay.Node,)
        fields = "__all__"


class ProductionTeamMemberNode(DjangoObjectType):
    class Meta:
        model = ProductionTeamMember
        interfaces = (relay.Node,)
        fields = "__all__"


class CrewMemberNode(DjangoObjectType):
    class Meta:
        model = CrewMember
        interfaces = (relay.Node,)
        fields = "__all__"


class ProductionContentWarningNode(DjangoObjectType):
    class Meta:
        model = ProductionContentWarning
        interfaces = (relay.Node,)
        fields = "__all__"


class ContentWarningNode(DjangoObjectType):
    class Meta:
        model = ContentWarning
        fields = ("short_description", "long_description")
        filter_fields = ("id",)
        interfaces = (relay.Node,)


class RelaxedCategoryNode(DjangoObjectType):
    class Meta:
        model = RelaxedCategory
        fields = (
            "short_description",
            "long_description",
            "help_text",
            "default_relaxed",
            "default_sensory_friendly",
        )
        filter_fields = ("id",)
        interfaces = (relay.Node,)


class ProductionByMethodOrderingFilter(django_filters.OrderingFilter):
    """Ordering filter for productions which adds start and end.

    Extends the default implementation of OrderingFitler to include ordering
    (ascending and descending) of production start and end time.
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.extra["choices"] += [
            ("start", "Start"),
            ("-start", "Start (descending)"),
            ("end", "End"),
            ("-end", "End (descending)"),
        ]

    def filter(self, query_set, value: str):
        """Fitler for start and end of production

        Adds following options:
         - 'start'
         - '-start' (Descending start)
         - 'end'
         - '-end' (Descending end)

        Args:
            query_set (QuerySet): The Queryset which is being filtered.
            value (str): The choices s(eg 'start')

        Returns:
            Queryset: The filtered Queryset
        """
        if value and "start" in value:
            return query_set.annotate_start().order_by("start")
        if value and "-start" in value:
            return query_set.annotate_start().order_by("-start")

        if value and "end" in value:
            return query_set.annotate_end().order_by("end")
        if value and "-end" in value:
            return query_set.annotate_end().order_by("-end")

        return super().filter(query_set, value)


class ProductionFilter(FilterSet, UserPermissionFilterMixin):
    """Filter for ProductionNode

    Extends filterset to include start and end filters.
    """

    start = django_filters.DateTimeFilter(method="start_filter")
    start__gte = django_filters.DateTimeFilter(method="start_filter")
    start__lte = django_filters.DateTimeFilter(method="start_filter")

    end = django_filters.DateTimeFilter(method="end_filter")
    end__gte = django_filters.DateTimeFilter(method="end_filter")
    end__lte = django_filters.DateTimeFilter(method="end_filter")

    search = django_filters.CharFilter(
        method="search_productions", label="Search"
    )

    @classmethod
    def start_filter(cls, query_set, value, date=None):
        return query_set.annotate_start().filter(**{value: date})

    @classmethod
    def end_filter(cls, query_set, value, date=None):
        return query_set.annotate_end().filter(**{value: date})

    @classmethod
    def search_productions(cls, queryset, _, value):
        """
        Given a query string, searches through the productions using the name of the production

        Args:
            queryset (Queryset): The productions queryset.
            value (str): The search query.

        Returns:
            Queryset: Filtered booking queryset.
        """
        query = Q()
        for word in value.split():
            query = query | Q(name__icontains=word)
        return queryset.filter(query)

    class Meta:
        model = Production
        exclude = ("poster_image", "featured_image", "cover_image")

    order_by = ProductionByMethodOrderingFilter()


class SalesBreakdownNode(graphene.ObjectType):
    total_payments = graphene.Int(required=True)
    total_card_payments = graphene.Int(required=True)
    total_refunds = graphene.Int(required=True)
    total_card_refunds = graphene.Int(required=True)
    net_transactions = graphene.Int(required=True)
    net_card_transactions = graphene.Int(required=True)
    provider_payment_value = graphene.Int(required=True)
    app_fee = graphene.Int(required=True)
    app_payment_value = graphene.Int(required=True)
    society_transfer_value = graphene.Int(required=True)
    society_revenue = graphene.Int(required=True)


class ProductionNode(PermissionsMixin, AssignedUsersMixin, DjangoObjectType):
    content_warnings = DjangoListField(ProductionContentWarningNode)
    crew = DjangoListField(CrewMemberNode)
    cast = DjangoListField(CastMemberNode)
    production_team = DjangoListField(ProductionTeamMemberNode)
    venues = DjangoListField("uobtheatre.venues.schema.VenueNode")
    ticket_types = DjangoListField("uobtheatre.tickets.schema.TicketTypeNode")

    start = graphene.DateTime()
    end = graphene.DateTime()

    is_bookable = graphene.Boolean(required=True)
    min_seat_price = graphene.Int()

    sales_breakdown = graphene.Field(SalesBreakdownNode)
    total_capacity = graphene.Int(required=True)
    total_tickets_sold = graphene.Int(required=True)

    short_description = graphene.String()

    def resolve_venues(self, info):
        return self.venues.distinct()

    def resolve_start(self, info):
        return self.start_date()

    def resolve_end(self, info):
        return self.end_date()

    def resolve_is_bookable(self, info):
        return self.is_bookable()

    def resolve_min_seat_price(self, info):
        return self.min_seat_price()

    def resolve_sales_breakdown(self, info):
        if not info.context.user.has_perm("productions.sales", self):
            return None

        return SalesBreakdownNode(**self.sales_breakdown())

    def resolve_total_capacity(self, info):
        return self.total_capacity

    def resolve_total_tickets_sold(self, info):
        return self.total_tickets_sold

    def resolve_content_warnings(self, info):
        return self.warnings_pivot.order_by("warning__short_description").all()

    @classmethod
    def get_queryset(cls, queryset, info):
        return queryset.user_can_see(info.context.user)

    class Meta:
        model = Production
        filterset_class = ProductionFilter
        interfaces = (relay.Node,)
        exclude = ("warnings_pivot",)


def _ticket_offer_node():
    # Returns the TicketOfferNode class, importing it here to avoid circular imports
    from uobtheatre.tickets.schema import TicketOfferNode

    return TicketOfferNode


class PerformanceSeatGroupNode(DjangoObjectType):
    capacity_remaining = graphene.Int()
    number_tickets_sold = graphene.Int()
    offers = graphene.List(
        graphene.NonNull(_ticket_offer_node),
        required=True,
        access_code=graphene.String(),
        description="The ticket offers the user can see. Offers behind an access code are included when the code is provided.",
    )

    def resolve_offers(self, info, access_code=None):
        return [
            offer
            for offer in self.offers.select_related(
                "ticket_type",
                "performance_seat_group__performance__production",
            )
            if offer.is_visible_to(info.context.user, access_code)
        ]

    def resolve_capacity_remaining(self, info):
        return self.performance.seat_group_capacity_remaining(self.seat_group)

    def resolve_number_tickets_sold(self, info):
        return (
            self.performance.total_tickets_sold(seat_group=self.seat_group)
            if info.context.user.has_perm(
                "view_production", self.performance.production
            )
            else None
        )

    class Meta:
        model = PerformanceSeatGroup
        fields = (
            "capacity",
            "capacity_remaining",
            "offers",
            "seat_group",
            "performance",
        )
        filter_fields = {}  # type: ignore
        interfaces = (relay.Node,)


class PerformanceFilter(FilterSet):
    """Filter for PerformanceNode.

    Extends filterset to include orderby start.
    """

    has_boxoffice_permissions = django_filters.BooleanFilter(
        method="has_boxoffice_perm_filter"
    )
    run_on = django_filters.DateFilter(method="run_on_filter")

    class Meta:
        model = Performance
        exclude = ("performance_seat_groups", "bookings")

    order_by = django_filters.OrderingFilter(fields=(("start"),))

    def has_boxoffice_perm_filter(self, query_set, _, has_permission=None):
        return query_set.has_boxoffice_permission(
            self.request.user, has_permission=has_permission
        )

    @classmethod
    def run_on_filter(cls, query_set, _, date=None):
        return query_set.running_on(date)


class PerformanceTicketsBreakdown(graphene.ObjectType):
    total_capacity = graphene.Int(required=True)
    total_tickets_sold = graphene.Int(required=True)
    total_tickets_checked_in = graphene.Int(required=True)
    total_tickets_to_check_in = graphene.Int(required=True)
    total_tickets_available = graphene.Int(required=True)


class PerformanceNode(DjangoObjectType):
    capacity_remaining = graphene.Int()
    ticket_options = graphene.List(
        PerformanceSeatGroupNode,
        description="The performance's seat groups and the ticket offers on each. Pass `accessCode` to `offers` to include offers unlocked by a code.",
    )
    min_seat_price = graphene.Int()
    duration_mins = graphene.Int()
    is_inperson = graphene.Boolean(required=True)
    is_online = graphene.Boolean(required=True)
    is_relaxed = graphene.Boolean()
    relaxed_name = graphene.String()
    relaxed_categories = graphene.List(RelaxedCategoryNode)
    sold_out = graphene.Boolean(required=True)
    is_bookable = graphene.Boolean(required=True)
    tickets_breakdown = graphene.Field(
        PerformanceTicketsBreakdown, required=True
    )
    sales_breakdown = graphene.Field(SalesBreakdownNode)

    def resolve_ticket_options(self, info):
        return self.performance_seat_groups.all()

    def resolve_capacity_remaining(self, info):
        return self.capacity_remaining

    def resolve_min_seat_price(self, info):
        return self.min_seat_price()

    def resolve_is_inperson(self, info):
        return True

    def resolve_is_online(self, info):
        return False

    def resolve_is_relaxed(self, info):
        return self.is_relaxed

    def resolve_relaxed_name(self, info):
        return self.relaxed_name

    def resolve_relaxed_categories(self, info):
        return self.relaxed_categories.all()

    def resolve_duration_mins(self, info):
        return self.duration.total_seconds() // 60

    def resolve_sold_out(self, info):
        return self.is_sold_out

    def resolve_tickets_breakdown(self, info):
        return PerformanceTicketsBreakdown(
            self.total_capacity,
            self.total_tickets_sold(),
            self.total_tickets_checked_in,
            self.total_tickets_unchecked_in,
            self.capacity_remaining,
        )

    def resolve_sales_breakdown(self, info):
        if not info.context.user.has_perm(
            "productions.sales",
            self.production,
        ):
            return None

        return SalesBreakdownNode(**self.sales_breakdown())

    def resolve_is_bookable(self, info):
        return self.is_bookable

    @classmethod
    def get_queryset(cls, queryset, info):
        return queryset.user_can_see(info.context.user)

    class Meta:
        model = Performance
        filterset_class = PerformanceFilter
        interfaces = (relay.Node,)
        exclude = ("performance_seat_groups",)


class Query(graphene.ObjectType):
    """Query for production module.

    These queries are appended to the main schema Query.
    """

    productions = DjangoFilterConnectionField(ProductionNode)
    performances = DjangoFilterConnectionField(PerformanceNode)
    warnings = DjangoFilterConnectionField(ContentWarningNode)
    relaxed_categories = DjangoFilterConnectionField(RelaxedCategoryNode)

    production = graphene.Field(
        ProductionNode, id=IdInputField(), slug=graphene.String()
    )
    performance = relay.Node.Field(PerformanceNode)

    def resolve_production(
        self, info, **args
    ):  # pylint: disable=redefined-builtin
        if all(arg is None for arg in args.values()):
            return None
        try:
            qs = Production.objects.user_can_see(info.context.user)
            return qs.get(**args)
        except Production.DoesNotExist:
            return None
