from django.contrib import admin

from .models import (
    Category, Color, Product, ProductFAQ, ProductImage, ProductShowcase,
    ProductVariant, Review, ReviewMedia, Wishlist, ProductAttribute
)


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("image", "image_url", "alt", "sort_order", "is_primary")


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ("size", "color", "stock", "price_override", "sku", "image_preview", "image", "image_url")
    readonly_fields = ("image_preview", "sku")

    def image_preview(self, obj):
        # Only show preview for saved objects, otherwise validation errors cause broken image icons
        if obj.pk and obj.image:
            from django.utils.html import format_html
            return format_html('<img src="{}" style="max-height: 40px; border-radius: 4px;" />', obj.image.url)
        return "No image"
    image_preview.short_description = "Preview"


class ProductFAQInline(admin.TabularInline):
    model = ProductFAQ
    extra = 1
    fields = ("question", "answer", "sort_order", "is_active")

class ProductAttributeInline(admin.TabularInline):
    model = ProductAttribute
    extra = 1
    fields = ("name", "value", "sort_order")


class ProductShowcaseInline(admin.TabularInline):
    model = ProductShowcase
    extra = 1
    fields = ("image", "image_url", "caption", "alt", "sort_order", "is_active")


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        "thumb", "name", "product_count", "sort_order",
        "is_active", "show_in_menu", "show_on_homepage",
    )
    list_display_links = ("thumb", "name")
    list_editable = ("sort_order", "is_active", "show_in_menu", "show_on_homepage")
    list_filter = ("is_active", "show_in_menu", "show_on_homepage")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("image_preview",)
    fieldsets = (
        ("Basics", {
            "fields": ("name", "slug", "parent", "sort_order", "is_active"),
        }),
        ("Where it shows on the website", {
            "fields": ("show_in_menu", "show_on_homepage"),
            "description": (
                "Menu = header + footer links. Homepage = 'Shop by Category' "
                "tiles (ordered by Sort order). Categories with no published "
                "products are hidden automatically."
            ),
        }),
        ("Image", {"fields": ("image", "image_preview", "image_alt")}),
        ("Description", {"fields": ("short_description", "long_description")}),
        ("SEO", {
            "fields": ("meta_title", "meta_description"),
            "classes": ("collapse",),
        }),
    )

    def get_queryset(self, request):
        from django.db.models import Count, Q
        return super().get_queryset(request).annotate(
            _product_count=Count(
                "products",
                filter=Q(products__status=Product.STATUS_PUBLISHED),
                distinct=True,
            )
        )

    def product_count(self, obj):
        return obj._product_count
    product_count.short_description = "Published products"
    product_count.admin_order_field = "_product_count"

    def thumb(self, obj):
        if obj.image:
            from django.utils.html import format_html
            return format_html(
                '<img src="{}" style="height:40px;width:32px;object-fit:cover;border-radius:4px;" />',
                obj.image.url,
            )
        return "—"
    thumb.short_description = "Image"

    def image_preview(self, obj):
        if obj and obj.pk and obj.image:
            from django.utils.html import format_html
            return format_html('<img src="{}" style="max-height:160px;border-radius:6px;" />', obj.image.url)
        return "No image uploaded — the homepage tile will use the first product photo."
    image_preview.short_description = "Preview"


@admin.register(Color)
class ColorAdmin(admin.ModelAdmin):
    list_display = ("name", "hex_code")
    search_fields = ("name",)


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = (
        "name", "sku", "category", "price", "sale_price",
        "status", "is_featured", "in_stock", "cod_available", "updated_at",
    )
    list_filter = ("status", "is_featured", "category", "in_stock", "cod_available")
    search_fields = ("name", "sku", "description")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("sku", "created_at", "updated_at")
    inlines = [
        ProductImageInline, ProductVariantInline,
        ProductAttributeInline, ProductFAQInline, ProductShowcaseInline,
    ]
    fieldsets = (
        ("Basics", {
            "fields": ("name", "slug", "sku", "category", "status",
                       "is_featured", "cod_available"),
        }),
        ("Description", {"fields": ("short_description", "description")}),
        ("Pricing", {"fields": ("price", "sale_price", "currency")}),
        ("Attributes", {
            "fields": ("fabric", "occasion", "care_instructions",
                       "country_of_origin", "in_stock"),
        }),
        ("SEO", {
            "fields": ("meta_title", "meta_description"),
            "classes": ("collapse",),
        }),
        ("Audit", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )


class ReviewMediaInline(admin.TabularInline):
    model = ReviewMedia
    extra = 0


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("product", "name", "rating", "is_approved", "created_at")
    list_filter = ("rating", "is_approved")
    search_fields = ("product__name", "name", "body")
    fields = ("product", "user", "name", "rating", "title", "body", "reviewer_image", "helpful_votes", "not_helpful_votes", "is_approved")
    inlines = [ReviewMediaInline]
    actions = ["approve_reviews", "reject_reviews"]

    def approve_reviews(self, request, qs):
        n = qs.update(is_approved=True)
        self.message_user(request, f"{n} reviews approved.")
    approve_reviews.short_description = "Approve selected reviews"

    def reject_reviews(self, request, qs):
        n = qs.update(is_approved=False)
        self.message_user(request, f"{n} reviews rejected.")
    reject_reviews.short_description = "Reject selected reviews"


@admin.register(Wishlist)
class WishlistAdmin(admin.ModelAdmin):
    list_display = ("user", "product", "created_at")
    search_fields = ("user__email", "product__name")
    readonly_fields = ("user", "product", "created_at")
