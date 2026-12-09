from django.urls import path

from .views import (
    admin_dashboard, admin_delete, api_admin_record, api_admin_table,
    api_database, api_public_booking, book_room, home, login_view, logout_view,
    simple_page,
)

urlpatterns = [
    path("", simple_page, name="home"),
    path("simple/", simple_page, name="simple_page"),
    path("login/", login_view, name="login"),
    path("logout/", logout_view, name="logout"),
    path("booking/", book_room, name="book_room"),
    path("admin/", admin_dashboard, name="admin_dashboard"),
    path("admin/<str:table_key>/<int:object_id>/delete/", admin_delete, name="admin_delete"),
    path("api/database/", api_database, name="api_database"),
    path("api/public/bookings/", api_public_booking, name="api_public_booking"),
    path("api/admin/<str:table>/", api_admin_table, name="api_admin_table"),
    path("api/admin/<str:table>/<int:object_id>/", api_admin_record, name="api_admin_record"),
]
