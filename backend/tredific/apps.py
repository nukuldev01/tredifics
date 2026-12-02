from django.contrib.admin.apps import AdminConfig


class TredificAdminConfig(AdminConfig):
    """Replaces django.contrib.admin so the admin home is our dashboard."""
    default_site = "tredific.admin_site.TredificAdminSite"
