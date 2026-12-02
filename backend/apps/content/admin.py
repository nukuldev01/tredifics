from django.contrib import admin
from django.utils.html import format_html

from .models import (
    Banner, ContactMessage, EmailLog, HomepageSection, NewsletterSubscriber, PopupReview, Reel,
    StaticPage, Testimonial,
)


@admin.register(StaticPage)
class StaticPageAdmin(admin.ModelAdmin):
    list_display = ("title", "slug", "is_published", "updated_at")
    list_filter = ("is_published",)
    search_fields = ("title", "body")
    prepopulated_fields = {"slug": ("title",)}


@admin.register(HomepageSection)
class HomepageSectionAdmin(admin.ModelAdmin):
    list_display = ("kind", "heading", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    list_filter = ("kind", "is_active")


@admin.register(Testimonial)
class TestimonialAdmin(admin.ModelAdmin):
    list_display = ("name", "rating", "location", "is_active", "sort_order")
    list_editable = ("rating", "is_active", "sort_order")


@admin.register(Banner)
class BannerAdmin(admin.ModelAdmin):
    list_display = ("preview", "kind", "headline", "sort_order", "is_active",
                    "updated_at")
    list_editable = ("sort_order", "is_active")
    list_filter = ("kind", "is_active")
    search_fields = ("headline", "subheadline")
    readonly_fields = ("created_at", "updated_at")
    fieldsets = (
        ("Slide", {
            "fields": ("kind", "eyebrow", "headline", "subheadline",
                       "sort_order", "is_active", "overlay_opacity"),
        }),
        ("Imagery", {
            "fields": ("image", "mobile_image", "image_url", "image_alt"),
        }),
        ("Call to action", {
            "fields": ("cta_label", "cta_url",
                       "cta_secondary_label", "cta_secondary_url"),
        }),
        ("Audit", {
            "fields": ("created_at", "updated_at"),
            "classes": ("collapse",),
        }),
    )

    def preview(self, obj):
        url = obj.src()
        if url:
            return format_html(
                '<img src="{}" style="height:40px;border-radius:4px;" />', url
            )
        return "—"


@admin.register(Reel)
class ReelAdmin(admin.ModelAdmin):
    list_display = ("thumb", "title", "creator_handle", "embed_url",
                    "has_video_file", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    list_filter = ("is_active",)
    search_fields = ("title", "embed_url", "creator_handle")
    fieldsets = (
        ("Reel Info", {
            "fields": ("title", "creator_handle", "sort_order", "is_active"),
        }),
        ("Video Source (Use either Video File or Embed URL)", {
            "fields": ("video_file", "embed_url"),
            "description": "Recommended: Upload an MP4 video file directly for 100% reliable, fast playback without Instagram iframe blocks. Alternatively, paste a public Instagram Reel or YouTube Shorts URL.",
        }),
        ("Thumbnail", {
            "fields": ("thumbnail", "thumbnail_url"),
        }),
    )

    def thumb(self, obj):
        url = obj.thumb_src()
        if url:
            return format_html(
                '<img src="{}" style="height:48px;width:32px;'
                'object-fit:cover;border-radius:4px;" />', url
            )
        return "—"

    def has_video_file(self, obj):
        return bool(obj.video_file)
    has_video_file.boolean = True
    has_video_file.short_description = "Uploaded MP4?"


@admin.register(PopupReview)
class PopupReviewAdmin(admin.ModelAdmin):
    list_display = ("avatar", "user_name", "rating", "title",
                    "product_name", "sort_order", "is_active")
    list_editable = ("sort_order", "is_active")
    list_filter = ("rating", "is_active")
    search_fields = ("user_name", "title", "comment", "product_name")

    def avatar(self, obj):
        url = obj.src()
        if url:
            return format_html(
                '<img src="{}" style="height:32px;width:32px;'
                'object-fit:cover;border-radius:50%;" />', url
            )
        return "—"


@admin.register(NewsletterSubscriber)
class NewsletterSubscriberAdmin(admin.ModelAdmin):
    list_display = ("email", "is_active", "created_at")
    list_filter = ("is_active",)
    search_fields = ("email",)
    readonly_fields = ("created_at",)


@admin.register(ContactMessage)
class ContactMessageAdmin(admin.ModelAdmin):
    list_display = ("created_at", "status", "name", "email", "phone",
                    "order_id", "subject")
    list_filter = ("status", "created_at")
    search_fields = ("name", "email", "phone", "order_id", "subject", "message")
    readonly_fields = ("name", "email", "phone", "order_id", "subject",
                       "message", "created_at", "reply_link")
    fields = ("status", "reply_link", "name", "email", "phone", "order_id",
              "subject", "message", "admin_notes", "created_at")
    actions = ["mark_read", "mark_replied"]

    def has_add_permission(self, request):
        return False  # messages only come from the website form

    def change_view(self, request, object_id, form_url="", extra_context=None):
        # Opening a new message marks it as read.
        ContactMessage.objects.filter(
            pk=object_id, status=ContactMessage.STATUS_NEW,
        ).update(status=ContactMessage.STATUS_READ)
        return super().change_view(request, object_id, form_url, extra_context)

    def reply_link(self, obj):
        from urllib.parse import quote
        subject = quote(f"Re: {obj.subject or 'your message to Tredific'}")
        return format_html(
            '<a class="button" href="mailto:{}?subject={}">Reply by email</a>',
            obj.email, subject,
        )
    reply_link.short_description = "Reply"

    def mark_read(self, request, qs):
        n = qs.update(status=ContactMessage.STATUS_READ)
        self.message_user(request, f"{n} message(s) marked read.")
    mark_read.short_description = "Mark selected as Read"

    def mark_replied(self, request, qs):
        n = qs.update(status=ContactMessage.STATUS_REPLIED)
        self.message_user(request, f"{n} message(s) marked replied.")
    mark_replied.short_description = "Mark selected as Replied"


@admin.register(EmailLog)
class EmailLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "success", "kind", "to", "subject")
    list_filter = ("success", "kind", "created_at")
    search_fields = ("to", "subject", "error")
    readonly_fields = ("created_at", "success", "kind", "to", "subject", "error")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
