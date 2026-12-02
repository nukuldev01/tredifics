from django.contrib import admin

from .dashboard import RANGES, build_dashboard


class TredificAdminSite(admin.AdminSite):
    site_header = "Tredific® Admin"
    site_title = "Tredific® Admin"
    index_title = "Dashboard"
    index_template = "admin/tredific_index.html"

    def index(self, request, extra_context=None):
        range_key = request.GET.get("range", "30")
        if range_key not in RANGES:
            range_key = "30"
        ctx = {"dash": build_dashboard(range_key), "ranges": RANGES,
               "range_key": range_key}
        ctx.update(extra_context or {})
        return super().index(request, extra_context=ctx)
