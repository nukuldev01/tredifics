from django.db.models import Avg, Count, Q
from django.db.models.functions import Coalesce
from django.utils.decorators import method_decorator
from django_ratelimit.decorators import ratelimit
from rest_framework import generics, permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter, SearchFilter
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.pagination import PageNumberPagination
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from .filters import ProductFilter
from .models import (
    Category, Color, Product, Review, ReviewMedia, Wishlist,
)
from .serializers import (
    CategorySerializer,
    ColorSerializer,
    ProductDetailSerializer,
    ProductListSerializer,
    ReviewSerializer,
    WishlistSerializer,
)


class CategoryPagination(PageNumberPagination):
    # Categories are few; return them all in one page so menus and the
    # homepage never silently miss any (the global default is 24).
    page_size = 100
    page_size_query_param = "page_size"
    max_page_size = 200


class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = CategorySerializer
    lookup_field = "slug"
    authentication_classes = []  # public endpoint — ignore any stale JWT
    pagination_class = CategoryPagination

    def get_queryset(self):
        qs = Category.objects.filter(is_active=True).annotate(
            product_count=Count(
                "products",
                filter=Q(products__status=Product.STATUS_PUBLISHED),
                distinct=True,
            )
        ).order_by("sort_order", "name")  # GROUP BY drops Meta.ordering
        if self.action == "list":
            # Hide empty categories from menus / homepage. A direct link to
            # an empty category page still works (retrieve).
            qs = qs.filter(product_count__gt=0)
        return qs


class ColorListView(generics.ListAPIView):
    queryset = Color.objects.all()
    serializer_class = ColorSerializer
    pagination_class = None
    authentication_classes = []  # public endpoint — ignore any stale JWT


class StandardResultsSetPagination(PageNumberPagination):
    page_size = 24
    page_size_query_param = "page_size"
    max_page_size = 100


def with_list_annotations(qs):
    """Effective price + approved-review stats in the main query, so product
    lists don't run 2 extra queries per product."""
    approved = Q(reviews__is_approved=True)
    return qs.annotate(
        eff_price=Coalesce("sale_price", "price"),
        avg_rating=Avg("reviews__rating", filter=approved),
        approved_review_count=Count("reviews", filter=approved, distinct=True),
    )


class EffectivePriceOrdering(OrderingFilter):
    """`?ordering=price` sorts by the price customers pay (sale price first)."""

    def get_ordering(self, request, queryset, view):
        ordering = super().get_ordering(request, queryset, view)
        if not ordering:
            return ordering
        return [
            {"price": "eff_price", "-price": "-eff_price"}.get(f, f) for f in ordering
        ]


class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    pagination_class = StandardResultsSetPagination
    filter_backends = (DjangoFilterBackend, SearchFilter, EffectivePriceOrdering)
    lookup_field = "slug"
    authentication_classes = []  # public endpoint — ignore any stale JWT
    filterset_class = ProductFilter
    search_fields = ("name", "description", "sku")
    ordering_fields = ("price", "eff_price", "created_at", "name")
    ordering = ("-created_at",)

    def get_queryset(self):
        return with_list_annotations(
            Product.objects.filter(status=Product.STATUS_PUBLISHED)
            .select_related("category")
            .prefetch_related("images", "variants__color", "faqs", "showcase",
                              "attributes")
        )

    def get_serializer_class(self):
        if self.action == "retrieve":
            return ProductDetailSerializer
        return ProductListSerializer

    @action(detail=False, methods=["get"], url_path="facets")
    def facets(self, request):
        qs = self.filter_queryset(self.get_queryset())
        colors = sorted(set(
            qs.values_list("variants__color__name", flat=True)
            .exclude(variants__color__name__isnull=True)
        ))
        sizes = sorted(set(
            qs.values_list("variants__size", flat=True)
            .exclude(variants__size__isnull=True)
        ))
        prices = [float(p) for p in qs.values_list("eff_price", flat=True) if p is not None]
        return Response({
            "colors": [c for c in colors if c],
            "sizes": [s for s in sizes if s],
            "min_price": min(prices) if prices else 0,
            "max_price": max(prices) if prices else 0,
            "count": qs.count(),
        })

    @action(detail=True, methods=["get"], url_path="related")
    def related(self, request, slug=None):
        """Return up to 8 related products in the same category, excluding self."""
        product = self.get_object()
        qs = with_list_annotations(
            Product.objects.filter(
                status=Product.STATUS_PUBLISHED, category=product.category,
            )
            .exclude(pk=product.pk)
            .prefetch_related("images", "variants__color")
        )[:8]
        return Response(
            ProductListSerializer(qs, many=True, context={"request": request}).data
        )


@method_decorator(
    ratelimit(key="ip", rate="10/h", method="POST", block=True), name="post"
)
class ReviewCreateView(generics.CreateAPIView):
    """Create a review, optionally with media files attached.

    Accepts both application/json and multipart/form-data. For the latter,
    attach files in the `media` field (can repeat).
    """
    queryset = Review.objects.all()
    serializer_class = ReviewSerializer
    permission_classes = [permissions.AllowAny]
    parser_classes = (MultiPartParser, FormParser)

    def create(self, request, *args, **kwargs):
        ser = self.get_serializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = request.user if request.user.is_authenticated else None
        review = ser.save(user=user)

        # Attach uploaded media files (if any)
        files = request.FILES.getlist("media")
        for i, f in enumerate(files):
            kind = ReviewMedia.MEDIA_VIDEO if str(f.content_type or "").startswith("video") \
                   else ReviewMedia.MEDIA_IMAGE
            ReviewMedia.objects.create(
                review=review, kind=kind, file=f, sort_order=i,
            )

        return Response(
            ReviewSerializer(review).data, status=status.HTTP_201_CREATED,
        )


class ReviewVoteView(generics.GenericAPIView):
    """Increment helpful or not_helpful votes for a review."""
    queryset = Review.objects.all()
    permission_classes = [permissions.AllowAny]

    @method_decorator(ratelimit(key="ip", rate="20/h", method="POST", block=True))
    def post(self, request, pk):
        from django.shortcuts import get_object_or_404
        review = get_object_or_404(Review, pk=pk)
        vote_type = request.data.get("vote")
        if vote_type == "helpful":
            review.helpful_votes += 1
            review.save(update_fields=["helpful_votes"])
        elif vote_type == "not_helpful":
            review.not_helpful_votes += 1
            review.save(update_fields=["not_helpful_votes"])
        else:
            return Response({"detail": "Invalid vote type."}, status=status.HTTP_400_BAD_REQUEST)
        
        return Response({
            "helpful_votes": review.helpful_votes,
            "not_helpful_votes": review.not_helpful_votes
        })


class WishlistViewSet(viewsets.ModelViewSet):
    """Per-user wishlist. GET /api/wishlist/ + POST + DELETE /api/wishlist/<id>/."""
    serializer_class = WishlistSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None  # return the whole wishlist (was capped at 24)

    def get_queryset(self):
        return (
            Wishlist.objects.filter(
                user=self.request.user, product__status=Product.STATUS_PUBLISHED,
            )
            .select_related("product", "product__category")
            .prefetch_related("product__images", "product__variants__color")
        )

    def perform_create(self, serializer):
        product = serializer.validated_data["product"]
        obj, _ = Wishlist.objects.get_or_create(
            user=self.request.user, product=product,
        )
        serializer.instance = obj

    @action(detail=False, methods=["post"], url_path="toggle")
    def toggle(self, request):
        """Toggle a product in/out of the wishlist by product id."""
        product_id = request.data.get("product_id") or request.data.get("product")
        if not product_id:
            return Response(
                {"detail": "product_id required"},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            product = Product.objects.get(pk=product_id)
        except Product.DoesNotExist:
            return Response({"detail": "Product not found"}, status=404)
        existing = Wishlist.objects.filter(
            user=request.user, product=product,
        ).first()
        if existing:
            existing.delete()
            return Response({"wishlisted": False})
        Wishlist.objects.create(user=request.user, product=product)
        return Response({"wishlisted": True})
