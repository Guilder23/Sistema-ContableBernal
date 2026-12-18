from django.urls import path

from . import views

app_name = 'obligaciones'

urlpatterns = [
	path('', views.index, name='index'),
	path('tipos/', views.tipos_obligaciones, name='tipos'),
	path('feriados/', views.dias_no_laborables, name='feriados'),
	path('configurar-cliente/', views.configurar_cliente, name='configurar_cliente'),
	path('generar/', views.generar, name='generar'),
	path('eliminar-masivo/', views.eliminar_obligaciones_masivo, name='eliminar_masivo'),
	path('<int:obligacion_id>/eliminar/', views.eliminar_obligacion, name='eliminar'),
	path('catalogo/crear/', views.crear_tipo, name='crear_tipo'),
	path('catalogo/<int:tipo_id>/editar/', views.editar_tipo, name='editar_tipo'),
	path('catalogo/<int:tipo_id>/estado/', views.cambiar_estado_tipo, name='cambiar_estado_tipo'),
	path('catalogo/<int:tipo_id>/eliminar/', views.eliminar_tipo, name='eliminar_tipo'),
	path('feriados/crear/', views.crear_dia_no_laborable, name='crear_dia_no_laborable'),
	path('feriados/<int:dia_id>/editar/', views.editar_dia_no_laborable, name='editar_dia_no_laborable'),
	path('feriados/<int:dia_id>/eliminar/', views.eliminar_dia_no_laborable, name='eliminar_dia_no_laborable'),
	path('<int:obligacion_id>/estado/', views.actualizar_estado, name='actualizar_estado'),
	path('<int:obligacion_id>/vencimiento/', views.actualizar_vencimiento, name='actualizar_vencimiento'),
]