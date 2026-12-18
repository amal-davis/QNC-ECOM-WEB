from django.urls import path

from . import views

app_name = "planner_api"
urlpatterns = [path("ping/", views.ping, name="ping")]
