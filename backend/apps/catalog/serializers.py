from rest_framework import serializers

from .models import (
    Category, Color, Product, ProductFAQ, ProductImage, ProductShowcase,
    ProductVariant, Review, ReviewMedia, Wishlist, ProductAttribute
)


def _absolutize(url, request):
    """Convert relative /media/ paths to absolute URLs using request host.
    Already-absolute URLs and empty strings pass through unchanged."""
    if not url:
        return ""
    if url.startswith("http://") or url.startswith("https://"):
        return url
    if request is not None:
        return request.build_absolute_uri(url)
    return url


class CategorySerializer(serializers.ModelSerializer):
    image_url = serializers.SerializerMethodField()
    product_count = serializers.SerializerMethodField()

    class Meta:
        model = Category
        fields = (
            "id", "name", "slug", "parent", "image_url", "image_alt",
            "short_description", "long_description", "sort_order",
            "show_in_menu", "show_on_homepage", "product_count",
            "meta_title", "meta_description",
        )

    def get_product_count(self, obj):
        # Annotated by CategoryViewSet; fall back to a query elsewhere.
        count = getattr(obj, "product_count", None)
        if count is None:
            count = obj.products.filter(status="published").count()
        return count

    def get_image_url(self, obj):
        request = self.context.get("request")
        if obj.image:
            return _absolutize(obj.image.url, request)
        # Fall back to first product image
        first_product = (
            obj.products.filter(status="published")
            .prefetch_related("images").first()
        )
        if first_product:
            first_image = first_product.images.first()
            if first_image:
                return _absolutize(first_image.src(), request)
        return ""


class ColorSerializer(serializers.ModelSerializer):
    class Meta:
        model = Color
        fields = ("id", "name", "hex_code")


class ProductImageSerializer(serializers.ModelSerializer):
    src = serializers.SerializerMethodField()

    class Meta:
        model = ProductImage
        fields = ("id", "src", "alt", "sort_order", "is_primary")

    def get_src(self, obj):
        return _absolutize(obj.src(), self.context.get("request"))


class ProductVariantSerializer(serializers.ModelSerializer):
    color = ColorSerializer(read_only=True)
    color_id = serializers.PrimaryKeyRelatedField(
        queryset=Color.objects.all(), write_only=True, source="color"
    )
    effective_price = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )
    src = serializers.SerializerMethodField()

    class Meta:
        model = ProductVariant
        fields = (
            "id", "size", "color", "color_id", "sku",
            "stock", "price_override", "effective_price", "src"
        )

    def get_src(self, obj):
        return _absolutize(obj.src(), self.context.get("request"))


class ReviewMediaSerializer(serializers.ModelSerializer):
    src = serializers.SerializerMethodField()

    class Meta:
        model = ReviewMedia
        fields = ("id", "kind", "src", "sort_order")

    def get_src(self, obj):
        return _absolutize(obj.src(), self.context.get("request"))


class ReviewSerializer(serializers.ModelSerializer):
    media = ReviewMediaSerializer(many=True, read_only=True)
    rating = serializers.IntegerField(min_value=1, max_value=5)
    reviewer_image_url = serializers.SerializerMethodField()

    class Meta:
        model = Review
        fields = ("id", "product", "name", "rating", "title", "body",
                  "media", "reviewer_image_url", "helpful_votes", "not_helpful_votes", "created_at")
        read_only_fields = ("created_at", "helpful_votes", "not_helpful_votes")

    def get_reviewer_image_url(self, obj):
        request = self.context.get("request")
        if obj.reviewer_image:
            return _absolutize(obj.reviewer_image.url, request)
        return ""


class ProductFAQSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductFAQ
        fields = ("id", "question", "answer", "sort_order")


class ProductAttributeSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductAttribute
        fields = ("id", "name", "value", "sort_order")


class ProductShowcaseSerializer(serializers.ModelSerializer):
    src = serializers.SerializerMethodField()

    class Meta:
        model = ProductShowcase
        fields = ("id", "src", "caption", "alt", "sort_order")

    def get_src(self, obj):
        return _absolutize(obj.src(), self.context.get("request"))


class ProductListSerializer(serializers.ModelSerializer):
    category = serializers.SlugRelatedField(slug_field="slug", read_only=True)
    images = ProductImageSerializer(many=True, read_only=True)
    colors = serializers.SerializerMethodField()
    sizes = serializers.SerializerMethodField()
    effective_price = serializers.DecimalField(
        max_digits=10, decimal_places=2, read_only=True
    )
    discount_percent = serializers.IntegerField(read_only=True)
    average_rating = serializers.SerializerMethodField()
    review_count = serializers.SerializerMethodField()

    class Meta:
        model = Product
        fields = (
            "id", "name", "slug", "sku", "category", "short_description",
            "price", "sale_price", "effective_price", "discount_percent",
            "currency", "is_featured", "in_stock", "cod_available",
            "images", "colors", "sizes", "average_rating", "review_count"
        )

    def get_average_rating(self, obj):
        avg = getattr(obj, "avg_rating", None)
        if avg is None and not hasattr(obj, "avg_rating"):
            ratings = list(obj.reviews.filter(is_approved=True).values_list("rating", flat=True))
            avg = sum(ratings) / len(ratings) if ratings else None
        return round(float(avg), 1) if avg else 0

    def get_review_count(self, obj):
        count = getattr(obj, "approved_review_count", None)
        if count is None:
            count = obj.reviews.filter(is_approved=True).count()
        return count

    def get_colors(self, obj):
        request = self.context.get("request")
        variants = obj.variants.all()  # uses the prefetched variants__color
        colors = {}
        for v in variants:
            if v.color.name not in colors:
                colors[v.color.name] = {
                    "name": v.color.name,
                    "hex_code": v.color.hex_code,
                    "src": _absolutize(v.src(), request) if v.src() else None
                }
            elif not colors[v.color.name]["src"] and v.src():
                colors[v.color.name]["src"] = _absolutize(v.src(), request)
        return list(colors.values())

    def get_sizes(self, obj):
        return sorted({v.size for v in obj.variants.all()})


class ProductDetailSerializer(ProductListSerializer):
    variants = ProductVariantSerializer(many=True, read_only=True)
    size_chart_url = serializers.SerializerMethodField()
    reviews = serializers.SerializerMethodField()
    faqs = serializers.SerializerMethodField()
    showcase = serializers.SerializerMethodField()
    attributes = ProductAttributeSerializer(many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + (
            "description", "fabric", "occasion", "care_instructions",
            "country_of_origin", "variants", "reviews",
            "faqs", "showcase", "attributes", "size_chart_url",
            "meta_title", "meta_description",
        )

    # Only active rows; filtered in Python so the prefetch is reused.
    def get_faqs(self, obj):
        rows = [f for f in obj.faqs.all() if f.is_active]
        return ProductFAQSerializer(rows, many=True, context=self.context).data

    def get_showcase(self, obj):
        rows = [s for s in obj.showcase.all() if s.is_active]
        return ProductShowcaseSerializer(rows, many=True, context=self.context).data

    def get_size_chart_url(self, obj):
        chart = getattr(obj.category, "size_chart", None)
        if chart:
            return _absolutize(chart.url, self.context.get("request"))
        return ""

    def get_reviews(self, obj):
        approved = obj.reviews.filter(is_approved=True).prefetch_related("media")
        return ReviewSerializer(approved, many=True, context=self.context).data


class WishlistSerializer(serializers.ModelSerializer):
    product = ProductListSerializer(read_only=True)
    product_id = serializers.PrimaryKeyRelatedField(
        queryset=Product.objects.all(), write_only=True, source="product",
    )

    class Meta:
        model = Wishlist
        fields = ("id", "product", "product_id", "created_at")
        read_only_fields = ("id", "created_at")
