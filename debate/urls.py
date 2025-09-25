from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'),
    path('create/', views.create_debate, name='create_debate'),
    path('room/<uuid:session_id>/', views.debate_room, name='debate_room'),
    path('room/<uuid:session_id>/conduct-round/', views.conduct_round, name='conduct_round'),
    path('room/<uuid:session_id>/evaluate/', views.evaluate_debate, name='evaluate_debate'),
    path('history/', views.history, name='history'),
    path('statistics/', views.statistics, name='statistics'),
]