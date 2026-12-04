import csv

from django import forms
from django.contrib import admin, messages
from django.contrib.admin.helpers import ActionForm
from django.urls import reverse
from django.db import transaction
from django.http import HttpResponse
from django.utils.html import format_html
from django.utils.safestring import mark_safe

from .models import (
    SIZE_CHOICES,
    Category, Color, Product, ProductFAQ, ProductImage, ProductShowcase,
    ProductVariant, Review, ReviewMedia, Wishlist, ProductAttribute
)


def _thumb(url, h=60):
    if not url:
        return "—"
    return format_html(
        '<img src="{}" style="height:{}px;max-width:{}px;object-fit:cover;border-radius:4px;" />',
        url, h, int(h * 0.8),
    )


class ProductImageInline(admin.TabularInline):
    model = ProductImage
    extra = 1
    fields = ("preview", "image", "image_url", "alt", "sort_order", "is_primary")
    readonly_fields = ("preview",)

    def preview(self, obj):
        return _thumb(obj.src() if obj and obj.pk else "")
    preview.short_description = "Preview"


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
        ("Image", {"fields": ("image", "image_preview", "image_alt", "size_chart")}),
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


class ProductAdminForm(forms.ModelForm):
    """Adds a quick 'generate variants' tool on top of the normal fields."""
    gen_sizes = forms.MultipleChoiceField(
        label="Sizes", choices=SIZE_CHOICES, required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    gen_colors = forms.ModelMultipleChoiceField(
        label="Colours", queryset=Color.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple,
        help_text="Missing a colour? Add it first under Catalog → Colors.",
    )
    gen_stock = forms.IntegerField(
        label="Stock for each new variant", min_value=0, initial=0, required=False,
    )

    class Meta:
        model = Product
        fields = "__all__"

    def clean(self):
        data = super().clean()
        sizes, colors = data.get("gen_sizes"), data.get("gen_colors")
        if bool(sizes) != bool(colors and colors.exists()):
            raise forms.ValidationError(
                "To generate variants, tick at least one size AND one colour "
                "(or leave both empty)."
            )
        sale, price = data.get("sale_price"), data.get("price")
        if sale is not None and price is not None and sale >= price:
            self.add_error("sale_price", "Sale price must be lower than the price (MRP).")
        return data


SIZE_ORDER = [code for code, _ in SIZE_CHOICES]
LOW_STOCK_LIMIT = 5  # total units at or below this show as "Low stock"


class ProductActionForm(ActionForm):
    """Adds a category picker next to the Action dropdown, used by
    'Move selected products to category'."""
    category = forms.ModelChoiceField(
        queryset=Category.objects.all(), required=False, label="Category",
        empty_label="— pick category —",
    )


def _published_flag(modeladmin, request, qs, status, label):
    n = qs.update(status=status)
    modeladmin.message_user(request, f"{n} product(s) {label}.")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    form = ProductAdminForm
    list_display = (
        "thumb", "name", "sku", "category", "sale_price", "price", "sizes_col",
        "colors_col", "stock_badge", "stock_total", "status", "is_featured",
        "row_actions",
    )
    list_display_links = ("thumb", "name")
    # Quick edits straight from the list (one Save button at the bottom saves
    # every changed row). Sizes / colours / stock live in the variants on the
    # product page.
    list_editable = ("category", "sale_price", "price", "status", "is_featured")
    list_filter = ("status", "is_featured", "category", "in_stock")
    search_fields = ("name", "sku", "description")
    prepopulated_fields = {"slug": ("name",)}
    readonly_fields = ("sku", "created_at", "updated_at", "stock_summary")
    list_per_page = 20
    action_form = ProductActionForm
    inlines = [
        ProductImageInline, ProductVariantInline,
        ProductAttributeInline, ProductFAQInline, ProductShowcaseInline,
    ]
    actions = [
        "move_to_category", "make_published", "make_draft", "make_featured",
        "make_unfeatured", "duplicate_products", "export_csv",
    ]
    fieldsets = (
        ("Basics", {
            "fields": ("name", "slug", "sku", "category", "status", "is_featured"),
        }),
        ("Description", {"fields": ("short_description", "description")}),
        ("Pricing", {
            "fields": ("price", "sale_price", "currency"),
            "description": "Price = MRP. Sale price = selling price (optional, must be lower). "
                           "The discount % is calculated automatically.",
        }),
        ("Attributes", {
            "fields": ("fabric", "occasion", "care_instructions", "country_of_origin"),
        }),
        ("Stock", {
            "fields": ("stock_summary", "in_stock"),
            "description": "\"In stock\" updates itself from the variant stock below. "
                           "Tick it by hand only for products without variants.",
        }),
        ("Quick-add variants (optional)", {
            "fields": ("gen_sizes", "gen_colors", "gen_stock"),
            "classes": ("collapse",),
            "description": "Tick sizes and colours, then Save: one variant is created "
                           "for every size × colour that doesn't exist yet. Existing "
                           "variants are never changed. Edit stock per row below afterwards.",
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

    def get_queryset(self, request):
        from django.db.models import Sum
        return (
            super().get_queryset(request)
            .select_related("category")
            .prefetch_related("images", "variants__color")
            .annotate(_stock=Sum("variants__stock"))
        )

    # ---- list columns ------------------------------------------------
    def thumb(self, obj):
        imgs = list(obj.images.all())
        primary = next((i for i in imgs if i.is_primary), imgs[0] if imgs else None)
        return _thumb(primary.src() if primary else "", 72)
    thumb.short_description = "Image"

    @admin.display(description="Sizes")
    def sizes_col(self, obj):
        sizes = sorted({v.size for v in obj.variants.all()},
                       key=lambda x: SIZE_ORDER.index(x) if x in SIZE_ORDER else 99)
        if not sizes:
            # No variants = customers can't pick a size, so it can't be bought.
            url = reverse("admin:catalog_product_change", args=[obj.pk]) + "#variants-group"
            return format_html(
                '<a href="{}" style="color:#c5221f;font-weight:600;font-size:12px;'
                'white-space:nowrap" title="No sizes yet: customers cannot buy this">'
                '+ Add variants</a>', url,
            )
        pill = ('<span style="display:inline-block;margin:1px;padding:1px 6px;'
                'border-radius:4px;background:#e8f0fe;color:#1a3d7c;'
                'font-size:11px;font-weight:600">{}</span>')
        return format_html(
            '<div style="max-width:150px">{}</div>',
            mark_safe("".join(pill.format(s) for s in sizes))  # sizes are fixed codes,
        )

    @admin.display(description="Colours")
    def colors_col(self, obj):
        colors = {}
        for v in obj.variants.all():
            colors.setdefault(v.color.name, v.color.hex_code or "#ccc")
        if not colors:
            return "—"
        from django.utils.html import escape
        dot = ('<span title="{n}" style="display:inline-block;width:16px;height:16px;'
               'margin:1px;border-radius:50%;background:{h};border:1px solid #ccc"></span>')
        return format_html(
            '<div style="max-width:110px">{}</div>',
            mark_safe("".join(dot.format(n=escape(n), h=escape(h)) for n, h in colors.items()))  # escaped above,
        )

    @admin.display(description="Stock", ordering="_stock")
    def stock_badge(self, obj):
        total = obj._stock
        if total is None:  # product without variants: use the manual tick
            ok, label = obj.in_stock, ("In stock" if obj.in_stock else "Out of stock")
            color = "#1e8e3e" if ok else "#c5221f"
        elif total == 0:
            label, color = "Out of stock", "#c5221f"
        elif total <= LOW_STOCK_LIMIT:
            label, color = "Low stock", "#e37400"
        else:
            label, color = "In stock", "#1e8e3e"
        return format_html(
            '<span style="display:inline-block;padding:3px 10px;border-radius:12px;'
            'background:{};color:#fff;font-size:11px;font-weight:600;white-space:nowrap">'
            '{}</span>', color, label,
        )

    @admin.display(description="Qty", ordering="_stock")
    def stock_total(self, obj):
        if obj._stock is None:
            return "—"
        return format_html(
            '<strong style="font-size:15px">{}</strong>', obj._stock,
        )

    @admin.display(description="Actions")
    def row_actions(self, obj):
        edit = reverse("admin:catalog_product_change", args=[obj.pk])
        delete = reverse("admin:catalog_product_delete", args=[obj.pk])
        btn = ('display:inline-block;padding:4px 7px;border-radius:4px;color:#fff;'
               'font-size:12px;font-weight:600;text-decoration:none;margin:1px;white-space:nowrap')
        return format_html(
            '<a href="{}" style="{};background:#1a73e8">✎ Edit</a>'
            '<a href="{}" title="Delete" style="{};background:#d93025">🗑</a>',
            edit, btn, delete, btn,
        )

    def get_changelist_form(self, request, **kwargs):
        """Plain dropdown for the editable Category column (no add/edit/
        delete icons next to it in every row)."""
        base = super().get_changelist_form(request, **kwargs)

        class Form(base):
            def __init__(self, *args, **kw):
                super().__init__(*args, **kw)
                field = self.fields.get("category")
                if field is not None:
                    field.widget = forms.Select(choices=field.choices)
                for name in ("price", "sale_price"):
                    if name in self.fields:
                        self.fields[name].widget.attrs.update(
                            {"style": "width:74px;font-size:12px", "step": "1"})

            def clean(self):
                data = super().clean()
                sale, price = data.get("sale_price"), data.get("price")
                if sale is not None and price is not None and sale >= price:
                    self.add_error(
                        "sale_price", "Sale price must be lower than MRP.")
                return data

        return Form

    # ---- move to category --------------------------------------------
    @admin.action(description="Move selected products to category (pick it in the box on the right)")
    def move_to_category(self, request, qs):
        cat_id = request.POST.get("category")
        if not cat_id:
            self.message_user(
                request, "Pick a category in the 'Category' box next to Action, then press Go.",
                messages.ERROR,
            )
            return
        category = Category.objects.filter(pk=cat_id).first()
        if not category:
            self.message_user(request, "That category no longer exists.", messages.ERROR)
            return
        n = qs.update(category=category)
        self.message_user(request, f"{n} product(s) moved to {category.name}.", messages.SUCCESS)

    def stock_summary(self, obj):
        if not obj or not obj.pk:
            return "Save the product first."
        variants = obj.variants.select_related("color")
        total = sum(v.stock for v in variants)
        out = sum(1 for v in variants if v.stock == 0)
        return f"{len(variants)} variants · {total} units in stock · {out} sold out"
    stock_summary.short_description = "Stock summary"

    # ---- variant generator ------------------------------------------
    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        sizes = form.cleaned_data.get("gen_sizes") or []
        colors = form.cleaned_data.get("gen_colors") or []
        stock = form.cleaned_data.get("gen_stock") or 0
        product = form.instance
        created = 0
        for color in colors:
            for size in sizes:
                _, made = ProductVariant.objects.get_or_create(
                    product=product, size=size, color=color,
                    defaults={"stock": stock},
                )
                created += int(made)
        if sizes and colors:
            self.message_user(
                request,
                f"{created} new variant(s) created"
                + ("" if created else " — all those size/colour combinations already existed") + ".",
                messages.SUCCESS if created else messages.WARNING,
            )

    # ---- bulk actions -------------------------------------------------
    @admin.action(description="Publish selected products")
    def make_published(self, request, qs):
        _published_flag(self, request, qs, Product.STATUS_PUBLISHED, "published")

    @admin.action(description="Move selected products to Draft (hide from site)")
    def make_draft(self, request, qs):
        _published_flag(self, request, qs, Product.STATUS_DRAFT, "moved to draft")

    @admin.action(description="Mark selected as Featured (Bestsellers)")
    def make_featured(self, request, qs):
        self.message_user(request, f"{qs.update(is_featured=True)} product(s) featured.")

    @admin.action(description="Remove Featured from selected")
    def make_unfeatured(self, request, qs):
        self.message_user(request, f"{qs.update(is_featured=False)} product(s) un-featured.")

    @admin.action(description="Duplicate selected products (as Draft)")
    def duplicate_products(self, request, qs):
        made = []
        for original in qs:
            with transaction.atomic():
                made.append(_duplicate_product(original))
        self.message_user(
            request,
            f"Created {len(made)} draft cop{'y' if len(made) == 1 else 'ies'}: "
            + ", ".join(p.name for p in made)
            + ". Edit them and set Status = Published when ready.",
        )

    @admin.action(description="Export selected products to CSV (Excel)")
    def export_csv(self, request, qs):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="tredific-products.csv"'
        response.write("\ufeff")  # so Excel opens UTF-8 (₹, names) correctly
        w = csv.writer(response)
        w.writerow(["Product", "SKU", "Category", "Status", "Price", "Sale price",
                    "Variant SKU", "Size", "Colour", "Stock"])
        for p in qs.select_related("category").prefetch_related("variants__color"):
            variants = list(p.variants.all()) or [None]
            for v in variants:
                w.writerow([
                    p.name, p.sku, p.category.name, p.status, p.price, p.sale_price or "",
                    v.sku if v else "", v.size if v else "",
                    v.color.name if v else "", v.stock if v else "",
                ])
        return response


def _duplicate_product(original):
    """Copy a product with its images, variants, attributes, FAQs and
    showcase rows. The copy is a Draft with a new slug and new SKUs."""
    from django.utils.text import slugify
    images = list(original.images.all())
    variants = list(original.variants.all())
    attrs = list(original.attributes.all())
    faqs = list(original.faqs.all())
    showcase = list(original.showcase.all())

    copy = Product.objects.get(pk=original.pk)
    copy.pk = None
    copy.id = None
    copy.name = f"{original.name} (copy)"
    base = slugify(copy.name)[:200]
    slug, n = base, 2
    while Product.objects.filter(slug=slug).exists():
        slug, n = f"{base}-{n}", n + 1
    copy.slug = slug
    copy.sku = ""  # regenerated on save
    copy.status = Product.STATUS_DRAFT
    copy.is_featured = False
    copy.save()

    for rows in (images, attrs, faqs, showcase):
        for r in rows:
            r.pk = None
            r.id = None
            r.product = copy
            r.save()
    for v in variants:
        v.pk = None
        v.id = None
        v.product = copy
        v.sku = ""  # regenerated from the new product SKU
        v.save()
    return copy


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
