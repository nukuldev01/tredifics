import csv

from django.contrib import admin
from django.http import HttpResponse

from .models import Order, OrderItem
from .services import apply_status, send_status_email


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    readonly_fields = ("product", "variant", "name", "sku", "size", "color",
                       "unit_price", "quantity", "image_url")
    can_delete = False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = (
        "display_id", "email", "shipping_country", "status", "payment_status",
        "grand_total", "currency", "tracking_number", "created_at",
    )
    list_display_links = ("display_id", "email")
    date_hierarchy = "created_at"
    list_filter = ("status", "payment_status", "shipping_country", "shipping_method")
    search_fields = ("id", "email", "phone", "tracking_number",
                     "razorpay_order_id", "razorpay_payment_id")
    readonly_fields = (
        "public_id", "razorpay_order_id", "razorpay_payment_id",
        "subtotal", "shipping_total", "tax_total", "discount_total", "grand_total",
        "shipping_address", "billing_address",
        "created_at", "updated_at", "shipped_at", "delivered_at",
    )
    inlines = [OrderItemInline]
    actions = ["mark_confirmed", "mark_shipped", "mark_delivered",
               "mark_cancelled", "export_csv"]

    fieldsets = (
        ("Status", {
            "fields": ("status", "payment_status", "notes"),
            "description": "Changing Status to Shipped, Delivered or Cancelled emails "
                           "the customer automatically. Fill the courier and tracking "
                           "number BEFORE marking Shipped so they're in the email.",
        }),
        ("Shipping & tracking", {
            "fields": ("courier_name", "tracking_number", "tracking_url",
                       "shipped_at", "delivered_at"),
        }),
        ("Customer", {
            "fields": ("user", "email", "phone"),
        }),
        ("Addresses", {
            "fields": ("shipping_address", "billing_address",
                       "shipping_country", "shipping_method"),
        }),
        ("Totals", {
            "fields": ("currency", "subtotal", "shipping_total",
                       "tax_total", "discount_total", "grand_total"),
        }),
        ("Payment", {
            "fields": ("razorpay_order_id", "razorpay_payment_id"),
            "classes": ("collapse",),
        }),
        ("Audit", {
            "fields": ("public_id", "created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    @admin.display(description="Order", ordering="id")
    def display_id(self, obj):
        return obj.display_id

    def save_model(self, request, obj, form, change):
        if change and "status" in form.changed_data:
            from django.utils import timezone
            now = timezone.now()
            if obj.status == Order.STATUS_SHIPPED and not obj.shipped_at:
                obj.shipped_at = now
            if obj.status == Order.STATUS_DELIVERED and not obj.delivered_at:
                obj.delivered_at = now
            super().save_model(request, obj, form, change)
            if send_status_email(obj):
                self.message_user(request, f"Status email sent to {obj.email}.")
            elif obj.status in (Order.STATUS_SHIPPED, Order.STATUS_DELIVERED,
                                Order.STATUS_CANCELLED):
                self.message_user(
                    request,
                    "Status saved, but the email to the customer FAILED — "
                    "see Content → Email logs.", level="warning",
                )
            return
        super().save_model(request, obj, form, change)

    def _bulk_status(self, request, queryset, status, label):
        changed = sum(apply_status(o, status) for o in queryset)
        self.message_user(
            request,
            f"{changed} order(s) marked {label}"
            + (" and customers emailed (see Content → Email logs)."
               if status != Order.STATUS_CONFIRMED else "."),
        )

    def mark_confirmed(self, request, qs):
        self._bulk_status(request, qs, Order.STATUS_CONFIRMED, "confirmed")
    mark_confirmed.short_description = "Mark selected orders as Confirmed"

    def mark_shipped(self, request, qs):
        self._bulk_status(request, qs, Order.STATUS_SHIPPED, "shipped")
    mark_shipped.short_description = "Mark selected as Shipped (emails customers)"

    def mark_delivered(self, request, qs):
        self._bulk_status(request, qs, Order.STATUS_DELIVERED, "delivered")
    mark_delivered.short_description = "Mark selected as Delivered (emails customers)"

    def mark_cancelled(self, request, qs):
        self._bulk_status(request, qs, Order.STATUS_CANCELLED, "cancelled")
    mark_cancelled.short_description = "Mark selected as Cancelled (emails customers)"

    @admin.action(description="Export selected orders to CSV (Excel)")
    def export_csv(self, request, qs):
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="tredific-orders.csv"'
        response.write("\ufeff")
        w = csv.writer(response)
        w.writerow(["Order", "Date", "Email", "Phone", "Name", "Address", "City",
                    "State", "PIN", "Country", "Items", "Total", "Currency",
                    "Status", "Payment", "Courier", "Tracking"])
        for o in qs.prefetch_related("items"):
            a = o.shipping_address or {}
            items = "; ".join(f"{i.quantity}x {i.name} ({i.color}/{i.size})" for i in o.items.all())
            w.writerow([
                o.display_id, o.created_at.strftime("%Y-%m-%d %H:%M"), o.email, o.phone,
                a.get("full_name", ""), " ".join(filter(None, [a.get("line1", ""), a.get("line2", "")])),
                a.get("city", ""), a.get("state", ""), a.get("postal_code", ""),
                o.shipping_country, items, o.grand_total, o.currency,
                o.get_status_display(), o.get_payment_status_display(),
                o.courier_name, o.tracking_number,
            ])
        return response
