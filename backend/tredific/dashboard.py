"""Numbers for the admin home dashboard. Read-only queries only."""
from datetime import timedelta
from decimal import Decimal

from django.db.models import Avg, Count, F, Q, Sum
from django.db.models.functions import TruncDate, TruncMonth
from django.urls import reverse
from django.utils import timezone

RANGES = {
    "today": "Today",
    "7": "Last 7 days",
    "30": "Last 30 days",
    "90": "Last 90 days",
    "all": "All time",
}

CURRENCY_SYMBOL = {"INR": "₹", "USD": "$", "GBP": "£", "CAD": "C$", "AED": "AED "}

LOW_STOCK = 3  # variants with 1..LOW_STOCK units left


def _money(amount, currency="INR"):
    amount = amount or Decimal("0")
    return f"{CURRENCY_SYMBOL.get(currency, currency + ' ')}{amount:,.0f}"


def _start(range_key, now):
    if range_key == "today":
        return timezone.localtime(now).replace(hour=0, minute=0, second=0, microsecond=0)
    if range_key == "all":
        return None
    return now - timedelta(days=int(range_key))


def _in_range(qs, start, field="created_at"):
    return qs.filter(**{f"{field}__gte": start}) if start else qs


def _chart(paid_orders, range_key, now):
    """Bars of paid revenue (INR) per day, or per month for 'All time'."""
    inr = paid_orders.filter(currency="INR")
    bars = []
    if range_key == "all":
        rows = {
            r["m"].strftime("%Y-%m"): r["v"]
            for r in inr.annotate(m=TruncMonth("created_at"))
            .values("m").annotate(v=Sum("grand_total"))
        }
        month = timezone.localdate(now).replace(day=1)
        for _ in range(12):
            key = month.strftime("%Y-%m")
            bars.append({"label": month.strftime("%b %y"), "value": rows.get(key, 0)})
            month = (month - timedelta(days=1)).replace(day=1)
        bars.reverse()
    else:
        days = 7 if range_key in ("today", "7") else int(range_key)
        first = timezone.localdate(now) - timedelta(days=days - 1)
        rows = {
            r["d"]: r["v"]
            for r in inr.filter(created_at__date__gte=first)
            .annotate(d=TruncDate("created_at")).values("d")
            .annotate(v=Sum("grand_total"))
        }
        for i in range(days):
            d = first + timedelta(days=i)
            bars.append({"label": d.strftime("%d %b"), "value": rows.get(d, 0)})
    top = max([b["value"] or 0 for b in bars] + [0])
    for b in bars:
        b["pct"] = int((b["value"] or 0) / top * 100) if top else 0
        b["text"] = _money(b["value"])
    return {"bars": bars, "max": _money(top)}


def build_dashboard(range_key="30"):
    from apps.catalog.models import Product, ProductVariant, Review, Wishlist
    from apps.content.models import ContactMessage, EmailLog, NewsletterSubscriber
    from apps.orders.models import Order, OrderItem
    from apps.payments.models import PaymentEvent
    from apps.users.models import User

    now = timezone.now()
    start = _start(range_key, now)
    orders = _in_range(Order.objects.all(), start)
    paid = orders.filter(payment_status=Order.PAYMENT_PAID)

    # --- Sales -----------------------------------------------------------
    revenue = [
        {"currency": r["currency"], "total": _money(r["t"], r["currency"]),
         "count": r["n"], "aov": _money(r["t"] / r["n"] if r["n"] else 0, r["currency"])}
        for r in paid.values("currency").annotate(t=Sum("grand_total"), n=Count("id"))
        .order_by("-t")
    ]
    order_url = reverse("admin:orders_order_changelist")
    status_counts = dict(orders.values_list("status").annotate(n=Count("id")))
    statuses = [
        {"label": label, "count": status_counts.get(key, 0),
         "url": f"{order_url}?status__exact={key}"}
        for key, label in Order.STATUS_CHOICES
    ]
    failed_payments = orders.filter(payment_status=Order.PAYMENT_FAILED).count()
    failed_events = _in_range(
        PaymentEvent.objects.filter(event__in=[
            PaymentEvent.EVENT_VERIFY_FAILED, PaymentEvent.EVENT_WEBHOOK_FAILED]),
        start,
    ).count()
    unpaid = orders.filter(payment_status=Order.PAYMENT_PENDING).exclude(
        status=Order.STATUS_CANCELLED).count()

    latest_orders = [
        {"id": o.display_id, "email": o.email, "total": _money(o.grand_total, o.currency),
         "status": o.get_status_display(), "payment": o.get_payment_status_display(),
         "country": o.shipping_country, "when": o.created_at,
         "url": reverse("admin:orders_order_change", args=[o.pk])}
        for o in Order.objects.order_by("-created_at")[:10]
    ]

    countries = list(
        paid.values("shipping_country").annotate(n=Count("id"), t=Sum("grand_total"))
        .order_by("-n")[:6]
    )

    top_products = list(
        _in_range(OrderItem.objects.filter(order__payment_status=Order.PAYMENT_PAID),
                  start, "order__created_at")
        .values("name").annotate(qty=Sum("quantity"),
                                 revenue=Sum(F("unit_price") * F("quantity")))
        .order_by("-qty")[:5]
    )
    for p in top_products:
        p["revenue"] = _money(p["revenue"])

    # --- Inventory -------------------------------------------------------
    live_variants = ProductVariant.objects.filter(product__status=Product.STATUS_PUBLISHED)
    out_of_stock = live_variants.filter(stock=0).count()
    low_qs = live_variants.filter(stock__gte=1, stock__lte=LOW_STOCK).select_related(
        "product", "color").order_by("stock")
    low_stock = [
        {"name": str(v), "stock": v.stock,
         "url": reverse("admin:catalog_product_change", args=[v.product_id])}
        for v in low_qs[:8]
    ]
    sold_out_but_listed = (
        Product.objects.filter(status=Product.STATUS_PUBLISHED, in_stock=True)
        .annotate(s=Sum("variants__stock")).filter(Q(s=0) | Q(s__isnull=True)).count()
    )

    # --- Reviews ---------------------------------------------------------
    review_url = reverse("admin:catalog_review_changelist")
    reviews = {
        "pending": Review.objects.filter(is_approved=False).count(),
        "pending_url": f"{review_url}?is_approved__exact=0",
        "new": _in_range(Review.objects.all(), start).count(),
        "avg": Review.objects.filter(is_approved=True).aggregate(a=Avg("rating"))["a"],
        "latest": [
            {"text": f"{r.rating}★ {r.name} on {r.product.name}",
             "approved": r.is_approved,
             "url": reverse("admin:catalog_review_change", args=[r.pk])}
            for r in Review.objects.select_related("product").order_by("-created_at")[:5]
        ],
    }

    # --- Customers, wishlist, newsletter --------------------------------
    customers = {
        "new": _in_range(User.objects.all(), start, "date_joined").count(),
        "total": User.objects.count(),
        "opt_in": User.objects.filter(marketing_opt_in=True).count(),
    }
    wishlist = list(
        Wishlist.objects.values("product__name").annotate(n=Count("id")).order_by("-n")[:5]
    )
    newsletter = {
        "new": _in_range(NewsletterSubscriber.objects.all(), start).count(),
        "total": NewsletterSubscriber.objects.filter(is_active=True).count(),
        "url": reverse("admin:content_newslettersubscriber_changelist"),
    }

    # --- Support + emails ------------------------------------------------
    support_url = reverse("admin:content_contactmessage_changelist")
    support = {
        "new": ContactMessage.objects.filter(status=ContactMessage.STATUS_NEW).count(),
        "in_range": _in_range(ContactMessage.objects.all(), start).count(),
        "url": f"{support_url}?status__exact=new",
        "latest": [
            {"text": f"{m.name}: {m.subject or m.message[:50]}",
             "status": m.get_status_display(), "when": m.created_at,
             "url": reverse("admin:content_contactmessage_change", args=[m.pk])}
            for m in ContactMessage.objects.order_by("-created_at")[:5]
        ],
    }
    mails = _in_range(EmailLog.objects.all(), start)
    email_url = reverse("admin:content_emaillog_changelist")
    emails = {
        "sent": mails.filter(success=True).count(),
        "failed": mails.filter(success=False).count(),
        "failed_url": f"{email_url}?success__exact=0",
        "last_error": (EmailLog.objects.filter(success=False).values_list("error", flat=True)
                       .first() or "")[:200],
    }

    return {
        "range_label": RANGES[range_key],
        "revenue": revenue,
        "statuses": statuses,
        "unpaid": unpaid,
        "failed_payments": failed_payments + failed_events,
        "latest_orders": latest_orders,
        "order_url": order_url,
        "countries": countries,
        "top_products": top_products,
        "chart": _chart(paid, range_key, now),
        "out_of_stock": out_of_stock,
        "low_stock": low_stock,
        "low_stock_limit": LOW_STOCK,
        "sold_out_but_listed": sold_out_but_listed,
        "reviews": reviews,
        "customers": customers,
        "wishlist": wishlist,
        "newsletter": newsletter,
        "support": support,
        "emails": emails,
    }
