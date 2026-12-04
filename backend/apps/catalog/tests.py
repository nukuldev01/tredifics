from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import override_settings
from rest_framework.test import APITestCase

from .models import Category, Color, Product, ProductVariant, Review

User = get_user_model()


def make_product(slug="test-kurti", sku="SKU-T",
                 status=Product.STATUS_PUBLISHED, price="1499"):
    category, _ = Category.objects.get_or_create(name="Kurti", slug="kurti")
    return Product.objects.create(
        name="Test Kurti", slug=slug, sku=sku, category=category,
        price=Decimal(price), status=status,
    )


class ProductAPITests(APITestCase):
    def setUp(self):
        self.published = make_product(slug="published-kurti", sku="SKU-P")
        self.draft = make_product(
            slug="draft-kurti", sku="SKU-D", status=Product.STATUS_DRAFT,
        )

    def test_list_returns_only_published(self):
        res = self.client.get("/api/products/")
        self.assertEqual(res.status_code, 200)
        slugs = [p["slug"] for p in res.data["results"]]
        self.assertIn("published-kurti", slugs)
        self.assertNotIn("draft-kurti", slugs)

    def test_detail_published(self):
        res = self.client.get("/api/products/published-kurti/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["slug"], "published-kurti")

    def test_detail_draft_is_404(self):
        self.assertEqual(
            self.client.get("/api/products/draft-kurti/").status_code, 404
        )

    def test_public_endpoint_ignores_stale_token(self):
        self.client.credentials(HTTP_AUTHORIZATION="Bearer not.a.real.jwt")
        self.assertEqual(self.client.get("/api/products/").status_code, 200)

    def test_search_matches_name(self):
        res = self.client.get("/api/products/?search=Kurti")
        self.assertEqual(res.status_code, 200)
        self.assertGreaterEqual(res.data["count"], 1)


@override_settings(RATELIMIT_ENABLE=False)
class ReviewTests(APITestCase):
    def setUp(self):
        self.product = make_product()

    def test_new_review_defaults_to_unapproved(self):
        res = self.client.post("/api/reviews/", {
            "product": self.product.id, "name": "Asha",
            "rating": 5, "body": "Lovely fabric",
        }, format="multipart")
        self.assertEqual(res.status_code, 201)
        self.assertFalse(Review.objects.get(product=self.product).is_approved)

    def test_rating_must_be_within_1_to_5(self):
        res = self.client.post("/api/reviews/", {
            "product": self.product.id, "name": "Bad", "rating": 9, "body": "x",
        }, format="multipart")
        self.assertEqual(res.status_code, 400)
        self.assertIn("rating", res.data)

    def test_only_approved_reviews_shown_on_product(self):
        Review.objects.create(product=self.product, name="Hidden",
                              rating=5, body="hidden", is_approved=False)
        Review.objects.create(product=self.product, name="Shown",
                              rating=4, body="shown", is_approved=True)
        res = self.client.get(f"/api/products/{self.product.slug}/")
        self.assertEqual(res.data["review_count"], 1)
        self.assertEqual([r["name"] for r in res.data["reviews"]], ["Shown"])


class WishlistTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="w@example.com", email="w@example.com",
            password="Str0ng-Pass-92xQ",
        )
        self.product = make_product()

    def test_wishlist_requires_authentication(self):
        self.assertEqual(self.client.get("/api/wishlist/").status_code, 401)

    def test_toggle_adds_then_removes(self):
        self.client.force_authenticate(self.user)
        added = self.client.post(
            "/api/wishlist/toggle/", {"product_id": self.product.id}, format="json"
        )
        self.assertTrue(added.data["wishlisted"])
        removed = self.client.post(
            "/api/wishlist/toggle/", {"product_id": self.product.id}, format="json"
        )
        self.assertFalse(removed.data["wishlisted"])


class CategoryAPITests(APITestCase):
    def _cat(self, name, products=0, **kw):
        cat = Category.objects.create(name=name, slug=name.lower(), **kw)
        for i in range(products):
            Product.objects.create(
                name=f"{name} {i}", slug=f"{name.lower()}-{i}",
                sku=f"SKU-{name}-{i}", category=cat, price=Decimal("999"),
            )
        return cat

    def test_list_hides_empty_and_inactive(self):
        self._cat("Full", products=2)
        self._cat("Empty")
        self._cat("Hidden", products=1, is_active=False)
        res = self.client.get("/api/categories/")
        self.assertEqual(res.status_code, 200)
        slugs = [c["slug"] for c in res.data["results"]]
        self.assertEqual(slugs, ["full"])
        self.assertEqual(res.data["results"][0]["product_count"], 2)

    def test_draft_products_not_counted(self):
        cat = self._cat("Mixed", products=1)
        Product.objects.create(name="d", slug="d", sku="SKU-D", category=cat,
                               price=Decimal("1"), status=Product.STATUS_DRAFT)
        res = self.client.get("/api/categories/")
        self.assertEqual(res.data["results"][0]["product_count"], 1)

    def test_flags_exposed(self):
        self._cat("Flag", products=1, show_in_menu=False, show_on_homepage=True)
        c = self.client.get("/api/categories/").data["results"][0]
        self.assertFalse(c["show_in_menu"])
        self.assertTrue(c["show_on_homepage"])

    def test_more_than_24_categories_returned(self):
        for i in range(30):
            self._cat(f"Cat{i:02d}", products=1)
        res = self.client.get("/api/categories/")
        self.assertEqual(len(res.data["results"]), 30)

    def test_empty_category_detail_still_works(self):
        self._cat("Empty")
        res = self.client.get("/api/categories/empty/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["product_count"], 0)

    def test_list_ordered_by_sort_order_then_name(self):
        self._cat("Bbb", products=1, sort_order=2)
        self._cat("Aaa", products=1, sort_order=2)
        self._cat("Zzz", products=1, sort_order=1)
        slugs = [c["slug"] for c in self.client.get("/api/categories/").data["results"]]
        self.assertEqual(slugs, ["zzz", "aaa", "bbb"])


from django.test import override_settings as _ovr


@_ovr(STATICFILES_STORAGE="django.contrib.staticfiles.storage.StaticFilesStorage")
class ProductAdminToolsTests(APITestCase):
    """Variant generator, bulk actions, duplicate, CSV, stock sync."""

    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="boss", email="boss@example.com", password="pw-12345-x")
        self.client.force_login(self.admin)
        self.cat = Category.objects.create(name="Kurti", slug="kurti")
        self.red = Color.objects.create(name="Red", hex_code="#f00")
        self.blue = Color.objects.create(name="Blue", hex_code="#00f")

    def _post_product(self, **extra):
        data = {
            "name": "Gen Kurti", "slug": "gen-kurti", "category": self.cat.pk,
            "status": "published", "price": "1999", "sale_price": "",
            "currency": "INR", "country_of_origin": "India",
            "short_description": "", "description": "",
        }
        for prefix in ("images", "variants", "attributes", "faqs", "showcase"):
            data.update({f"{prefix}-TOTAL_FORMS": "0", f"{prefix}-INITIAL_FORMS": "0",
                         f"{prefix}-MIN_NUM_FORMS": "0", f"{prefix}-MAX_NUM_FORMS": "1000"})
        data.update(extra)
        return self.client.post("/admin/catalog/product/add/", data)

    def test_variant_generator_creates_every_combination(self):
        res = self._post_product(gen_sizes=["S", "M", "L"],
                                 gen_colors=[self.red.pk, self.blue.pk], gen_stock="5")
        self.assertEqual(res.status_code, 302, getattr(res, "context", None) and res.context["adminform"].form.errors)
        p = Product.objects.get(slug="gen-kurti")
        self.assertEqual(p.variants.count(), 6)
        self.assertTrue(all(v.stock == 5 for v in p.variants.all()))
        self.assertTrue(p.in_stock)
        self.assertTrue(p.sku.startswith("TRD-KURT-"))

    def test_generator_needs_both_sizes_and_colours(self):
        res = self._post_product(gen_sizes=["S"])
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(slug="gen-kurti").exists())

    def test_sale_price_must_be_lower(self):
        res = self._post_product(sale_price="2500")
        self.assertEqual(res.status_code, 200)
        self.assertFalse(Product.objects.filter(slug="gen-kurti").exists())

    def _product_with_variants(self):
        p = Product.objects.create(name="Base", slug="base", category=self.cat,
                                   price=Decimal("1000"))
        ProductVariant.objects.create(product=p, size="M", color=self.red, stock=2)
        ProductVariant.objects.create(product=p, size="L", color=self.red, stock=0)
        return p

    def test_duplicate_action(self):
        p = self._product_with_variants()
        self.client.post("/admin/catalog/product/", {
            "action": "duplicate_products", "_selected_action": [p.pk]})
        copy = Product.objects.exclude(pk=p.pk).get()
        self.assertEqual(copy.status, Product.STATUS_DRAFT)
        self.assertEqual(copy.variants.count(), 2)
        self.assertNotEqual(copy.sku, p.sku)
        self.assertTrue(all(v.sku.startswith(copy.sku) for v in copy.variants.all()))

    def test_publish_and_draft_actions(self):
        p = self._product_with_variants()
        self.client.post("/admin/catalog/product/", {
            "action": "make_draft", "_selected_action": [p.pk]})
        p.refresh_from_db()
        self.assertEqual(p.status, Product.STATUS_DRAFT)

    def test_csv_export(self):
        p = self._product_with_variants()
        res = self.client.post("/admin/catalog/product/", {
            "action": "export_csv", "_selected_action": [p.pk]})
        self.assertEqual(res["Content-Type"], "text/csv; charset=utf-8")
        body = res.content.decode("utf-8-sig")
        self.assertIn("Variant SKU", body)
        self.assertEqual(body.count("Base"), 2)  # one row per variant

    def test_in_stock_follows_variant_stock(self):
        p = self._product_with_variants()
        self.assertTrue(Product.objects.get(pk=p.pk).in_stock)
        ProductVariant.objects.filter(product=p).update(stock=0)
        v = p.variants.first()
        v.save()  # any variant save re-syncs
        self.assertFalse(Product.objects.get(pk=p.pk).in_stock)
        v.stock = 3
        v.save()
        self.assertTrue(Product.objects.get(pk=p.pk).in_stock)

    def test_only_one_primary_image(self):
        from .models import ProductImage
        p = self._product_with_variants()
        a = ProductImage.objects.create(product=p, image_url="https://x/a.jpg", is_primary=True)
        ProductImage.objects.create(product=p, image_url="https://x/b.jpg", is_primary=True)
        a.refresh_from_db()
        self.assertFalse(a.is_primary)

    def test_product_change_page_renders(self):
        p = self._product_with_variants()
        res = self.client.get(f"/admin/catalog/product/{p.pk}/change/")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Quick-add variants")
        self.assertNotContains(res, "cod_available")


class StorefrontPriceAndSpeedTests(APITestCase):
    def setUp(self):
        self.cat = Category.objects.create(name="Dress", slug="dress")
        color = Color.objects.create(name="Black")
        for i, (price, sale) in enumerate([(3000, 900), (1500, None), (2000, 1800)]):
            p = Product.objects.create(name=f"P{i}", slug=f"p{i}", category=self.cat,
                                       price=Decimal(price),
                                       sale_price=Decimal(sale) if sale else None)
            ProductVariant.objects.create(product=p, size="M", color=color, stock=1)

    def test_price_filter_uses_sale_price(self):
        res = self.client.get("/api/products/?max_price=1000")
        self.assertEqual([p["slug"] for p in res.data["results"]], ["p0"])

    def test_sort_by_price_uses_sale_price(self):
        res = self.client.get("/api/products/?ordering=price")
        self.assertEqual([p["slug"] for p in res.data["results"]], ["p0", "p1", "p2"])

    def test_facets_use_selling_price(self):
        res = self.client.get("/api/products/facets/")
        self.assertEqual(res.data["min_price"], 900.0)

    def test_list_query_count_does_not_grow_per_product(self):
        from django.db import connection
        from django.test.utils import CaptureQueriesContext
        with CaptureQueriesContext(connection) as small:
            self.client.get("/api/products/")
        color = Color.objects.first()
        for i in range(10):
            p = Product.objects.create(name=f"X{i}", slug=f"x{i}", category=self.cat,
                                       price=Decimal("999"))
            ProductVariant.objects.create(product=p, size="S", color=color, stock=1)
        with CaptureQueriesContext(connection) as big:
            self.client.get("/api/products/")
        self.assertEqual(len(small), len(big))

    def test_size_chart_url_in_detail(self):
        res = self.client.get("/api/products/p0/")
        self.assertIn("size_chart_url", res.data)


class WishlistTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username="w", email="w@example.com", password="pw-12345-x")
        self.client.force_authenticate(self.user)
        cat = Category.objects.create(name="Top", slug="top")
        self.products = [Product.objects.create(name=f"T{i}", slug=f"t{i}", category=cat,
                                                price=Decimal("500")) for i in range(30)]

    def test_toggle_and_full_list(self):
        for p in self.products:
            self.client.post("/api/wishlist/toggle/", {"product_id": p.pk}, format="json")
        res = self.client.get("/api/wishlist/")
        self.assertEqual(len(res.data), 30)  # no longer capped at 24
        r = self.client.post("/api/wishlist/toggle/", {"product_id": self.products[0].pk}, format="json")
        self.assertFalse(r.data["wishlisted"])

    def test_add_is_idempotent_for_merge(self):
        for _ in range(2):
            r = self.client.post("/api/wishlist/", {"product_id": self.products[0].pk}, format="json")
            self.assertIn(r.status_code, (200, 201))
        self.assertEqual(len(self.client.get("/api/wishlist/").data), 1)

    def test_draft_products_hidden(self):
        self.client.post("/api/wishlist/toggle/", {"product_id": self.products[0].pk}, format="json")
        Product.objects.filter(pk=self.products[0].pk).update(status=Product.STATUS_DRAFT)
        self.assertEqual(len(self.client.get("/api/wishlist/").data), 0)

    def test_needs_login(self):
        self.client.force_authenticate(None)
        self.assertEqual(self.client.get("/api/wishlist/").status_code, 401)


class InactiveRowsHiddenTests(APITestCase):
    def test_inactive_faq_and_showcase_not_returned(self):
        from .models import ProductFAQ, ProductShowcase
        p = make_product(slug="faq-kurti", sku="SKU-F")
        ProductFAQ.objects.create(product=p, question="Shown?", answer="yes")
        ProductFAQ.objects.create(product=p, question="Is COD available?", answer="no", is_active=False)
        ProductShowcase.objects.create(product=p, image_url="https://x/1.jpg", is_active=False)
        data = self.client.get("/api/products/faq-kurti/").data
        self.assertEqual([f["question"] for f in data["faqs"]], ["Shown?"])
        self.assertEqual(data["showcase"], [])


@_ovr(STATICFILES_STORAGE="django.contrib.staticfiles.storage.StaticFilesStorage")
class ProductListPageTests(APITestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser(
            username="lister", email="lister@example.com", password="pw-12345-x")
        self.client.force_login(self.admin)
        self.kurti = Category.objects.create(name="Kurti", slug="kurti")
        self.dress = Category.objects.create(name="Dress", slug="dress")
        red = Color.objects.create(name="Maroon", hex_code="#800000")
        self.p = Product.objects.create(name="Maroon Kurta Set", slug="maroon", category=self.kurti,
                                        price=Decimal("2599"), sale_price=Decimal("1221"))
        for size in ("XL", "S", "M"):
            ProductVariant.objects.create(product=self.p, size=size, color=red, stock=15)

    def test_list_shows_new_columns(self):
        res = self.client.get("/admin/catalog/product/")
        self.assertEqual(res.status_code, 200)
        html = res.content.decode()
        for text in ('name="form-0-sale_price"', 'value="1221.00"', 'value="2599.00"',
                     'name="form-0-status"', 'name="form-0-is_featured"',
                     "In stock", "#800000", "Edit", "Delete"):
            self.assertIn(text, html)
        # sizes in S, M, XL order
        self.assertLess(html.index(">S<"), html.index(">M<"))
        self.assertLess(html.index(">M<"), html.index(">XL<"))

    def test_low_and_out_of_stock_badges(self):
        ProductVariant.objects.filter(product=self.p).update(stock=1)
        self.assertContains(self.client.get("/admin/catalog/product/"), "Low stock")
        ProductVariant.objects.filter(product=self.p).update(stock=0)
        self.assertContains(self.client.get("/admin/catalog/product/"), "Out of stock")

    def test_move_to_category_action(self):
        self.client.post("/admin/catalog/product/", {
            "action": "move_to_category", "_selected_action": [self.p.pk],
            "category": self.dress.pk})
        self.p.refresh_from_db()
        self.assertEqual(self.p.category, self.dress)

    def test_move_without_category_changes_nothing(self):
        self.client.post("/admin/catalog/product/", {
            "action": "move_to_category", "_selected_action": [self.p.pk]})
        self.p.refresh_from_db()
        self.assertEqual(self.p.category, self.kurti)

    def test_category_editable_in_list(self):
        res = self.client.get("/admin/catalog/product/")
        self.assertContains(res, 'name="form-0-category"')
        res = self._list_save(category=self.dress.pk)
        self.assertEqual(res.status_code, 302)
        self.p.refresh_from_db()
        self.assertEqual(self.p.category, self.dress)

    def _list_save(self, **override):
        row = {"category": self.p.category_id, "sale_price": "1221", "price": "2599",
               "status": "published", "is_featured": ""}
        row.update(override)
        data = {"form-TOTAL_FORMS": "1", "form-INITIAL_FORMS": "1",
                "form-MIN_NUM_FORMS": "0", "form-MAX_NUM_FORMS": "1000",
                "form-0-id": str(self.p.pk), "_save": "Save"}
        for k, v in row.items():
            if k == "is_featured" and not v:
                continue  # unticked checkbox is simply not sent
            data[f"form-0-{k}"] = str(v)
        return self.client.post("/admin/catalog/product/", data)

    def test_price_status_featured_editable_in_list(self):
        res = self._list_save(sale_price="999", price="1999", status="draft", is_featured="on")
        self.assertEqual(res.status_code, 302)
        self.p.refresh_from_db()
        self.assertEqual((self.p.sale_price, self.p.price, self.p.status, self.p.is_featured),
                         (Decimal("999"), Decimal("1999"), "draft", True))

    def test_list_rejects_sale_price_above_mrp(self):
        res = self._list_save(sale_price="3000", price="2599")
        self.assertEqual(res.status_code, 200)
        self.assertContains(res, "Sale price must be lower than MRP")
        self.p.refresh_from_db()
        self.assertEqual(self.p.sale_price, Decimal("1221"))

    def test_product_without_variants_flagged(self):
        Product.objects.create(name="No Sizes", slug="no-sizes", category=self.kurti,
                               price=Decimal("999"))
        res = self.client.get("/admin/catalog/product/")
        self.assertContains(res, "+ Add variants")
        self.assertContains(res, "#variants-group")
