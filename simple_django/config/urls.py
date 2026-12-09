from django.contrib.staticfiles.views import serve as static_serve
from django.urls import include, path

urlpatterns = [
    path('', include('pages.urls')),
    path('static/<path:path>', static_serve, name='static'),
]

