from django.urls import path

from .views import (
    admin_dashboard, admin_delete, api_admin_database_operation, api_admin_record, api_admin_table,
    api_admin_available_beds, api_admin_finance_report, api_admin_placement, api_database, api_public_booking, book_room, home, login_view, logout_view,
    robots_txt, simple_page, site_map, sitemap_xml,
)

urlpatterns = [
    path("", simple_page, name="home"),
    path("sitemap/", site_map, name="site_map"),
    path("sitemap.xml", sitemap_xml, name="sitemap_xml"),
    path("robots.txt", robots_txt, name="robots_txt"),
    path("simple/", simple_page, name="simple_page"),
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("booking/", book_room, name="book_room"),
    path("admin/", admin_dashboard, name="admin_dashboard"),
    path("admin/<str:table_key>/<int:object_id>/delete/", admin_delete, name="admin_delete"),
    path("api/database/", api_database, name="api_database"),
    path("api/public/bookings/", api_public_booking, name="api_public_booking"),
    path("api/admin/database/<str:action>/", api_admin_database_operation, name="api_admin_database_operation"),
    path("api/admin/available-beds/", api_admin_available_beds, name="api_admin_available_beds"),
    path("api/admin/placement/", api_admin_placement, name="api_admin_placement"),
    path("api/admin/finance-report/", api_admin_finance_report, name="api_admin_finance_report"),
    path("api/admin/<str:table>/", api_admin_table, name="api_admin_table"),
    path("api/admin/<str:table>/<int:object_id>/", api_admin_record, name="api_admin_record"),
]
