from django.urls import path
from . import views

app_name = 'inventory'

urlpatterns = [
    path('', views.collection_list, name='collection_list'),
    path('register/', views.register, name='register'),
    path('add/', views.item_create, name='item_create'),
    path('edit/<int:pk>/', views.item_update, name='item_update'),
    path('delete/<int:pk>/', views.item_delete, name='item_delete'),
    
    # Новий маршрут для AJAX-пошуку ігор
    path('api/search-games/', views.search_games, name='search_games'),
]