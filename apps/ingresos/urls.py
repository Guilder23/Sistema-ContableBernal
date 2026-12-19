from django.urls import path

from . import views

app_name = 'ingresos'

urlpatterns = [
	path('', views.index, name='index'),
	path('cliente/<int:cliente_id>/cobrar/', views.cobrar_cliente, name='cobrar_cliente'),
]