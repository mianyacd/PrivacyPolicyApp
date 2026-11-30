from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('result/', views.result, name='result'),
    path("label/<str:party>/<str:label>/", views.label_detail, name="label_detail"),

]
