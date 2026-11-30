from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('result/', views.result, name='result'),
    path('quiz/questions/', views.quiz_questions, name='quiz_questions'),
    path('quiz/answer/', views.quiz_answer, name='quiz_answer'),
    path("label/<str:party>/<str:label>/", views.label_detail, name="label_detail"),

]
