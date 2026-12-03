from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Banner, NewsletterSubscriber, StaticPage


class ContentAPITests(APITestCase):
    def test_banners_returns_only_active(self):
        Banner.objects.create(kind="brand_story", headline="Active", is_active=True)
        Banner.objects.create(kind="promo", headline="Inactive", is_active=False)
        res = self.client.get("/api/content/banners/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data), 1)
        self.assertEqual(res.data[0]["headline"], "Active")

    def test_banners_ignore_stale_token(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer junk.token")
        self.assertEqual(self.client.get("/api/content/banners/").status_code, 200)

    def test_static_page_detail(self):
        StaticPage.objects.create(
            title="About Us", slug="about-us", body="Hello", is_published=True,
        )
        res = self.client.get("/api/content/pages/about-us/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["slug"], "about-us")

    def test_unpublished_static_page_404(self):
        StaticPage.objects.create(
            title="Hidden", slug="hidden", body="x", is_published=False,
        )
        self.assertEqual(
            self.client.get("/api/content/pages/hidden/").status_code, 404
        )


@override_settings(RATELIMIT_ENABLE=False)
class NewsletterTests(APITestCase):
    def test_subscribe(self):
        res = self.client.post(
            "/api/content/newsletter/", {"email": "fan@example.com"}, format="json"
        )
        self.assertEqual(res.status_code, 201)
        self.assertEqual(NewsletterSubscriber.objects.count(), 1)

    def test_subscribe_is_idempotent_case_insensitive(self):
        self.client.post(
            "/api/content/newsletter/", {"email": "fan@example.com"}, format="json"
        )
        self.client.post(
            "/api/content/newsletter/", {"email": "FAN@example.com"}, format="json"
        )
        self.assertEqual(NewsletterSubscriber.objects.count(), 1)

    def test_subscribe_rejects_invalid_email(self):
        res = self.client.post(
            "/api/content/newsletter/", {"email": "not-an-email"}, format="json"
        )
        self.assertEqual(res.status_code, 400)


class ContactAndEmailLogTests(APITestCase):
    def test_contact_message_saved_and_alert_logged(self):
        from django.core import mail
        from .models import ContactMessage, EmailLog
        res = self.client.post("/api/content/contact/", {
            "name": "Asha", "email": "asha@example.com", "phone": "999",
            "order_id": "TRD-1", "subject": "Size", "message": "Need XL",
        }, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(ContactMessage.objects.get().status, "new")
        self.assertEqual(len(mail.outbox), 1)
        log = EmailLog.objects.get()
        self.assertTrue(log.success)
        self.assertEqual(log.kind, EmailLog.KIND_CONTACT)

    def test_contact_requires_message(self):
        res = self.client.post("/api/content/contact/", {
            "name": "A", "email": "a@example.com"}, format="json")
        self.assertEqual(res.status_code, 400)

    def test_failed_email_is_logged_not_raised(self):
        from unittest import mock
        from .mail import send_logged_mail
        from .models import EmailLog
        with mock.patch("apps.content.mail.send_mail", side_effect=OSError("smtp down")):
            ok = send_logged_mail("s", "m", "x@example.com", kind="login_otp")
        self.assertFalse(ok)
        log = EmailLog.objects.get()
        self.assertFalse(log.success)
        self.assertIn("smtp down", log.error)


@override_settings(
    STATICFILES_STORAGE="django.contrib.staticfiles.storage.StaticFilesStorage")
class AdminDashboardTests(APITestCase):
    def setUp(self):
        from django.contrib.auth import get_user_model
        self.admin = get_user_model().objects.create_superuser(
            username="boss", email="boss@example.com", password="pw-12345-x")

    def test_dashboard_renders_for_every_range(self):
        from decimal import Decimal
        from apps.orders.models import Order
        Order.objects.create(email="c@example.com", shipping_address={},
                             grand_total=Decimal("1500"),
                             payment_status=Order.PAYMENT_PAID, status="confirmed")
        self.client.force_login(self.admin)
        for r in ["today", "7", "30", "90", "all", "bogus"]:
            res = self.client.get(f"/admin/?range={r}")
            self.assertEqual(res.status_code, 200, r)
            self.assertContains(res, "Sales (paid)")
        self.assertContains(self.client.get("/admin/?range=30"), "₹1,500")

    def test_dashboard_needs_login(self):
        res = self.client.get("/admin/")
        self.assertEqual(res.status_code, 302)


class ReelEmbedTests(APITestCase):
    def test_instagram_links_become_embed_urls(self):
        from .models import Reel
        cases = {
            "https://www.instagram.com/tredific/reel/C6SY3v6v6gE/": "C6SY3v6v6gE",
            "https://www.instagram.com/reel/DJgVg5cvvps/?igsh=abc": "DJgVg5cvvps",
            "https://www.instagram.com/p/ABC_123/": "ABC_123",
        }
        for i, (url, code) in enumerate(cases.items()):
            Reel.objects.create(title=f"r{i}", embed_url=url, sort_order=i)
        res = self.client.get("/api/content/reels/")
        got = [r["embed_iframe_src"] for r in res.data]
        self.assertEqual(got, [f"https://www.instagram.com/reel/{c}/embed/" for c in cases.values()])
