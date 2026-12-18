from django.contrib import admin

from .models import EntradaHistorial


@admin.register(EntradaHistorial)
class EntradaHistorialAdmin(admin.ModelAdmin):
	list_display = ('creado_en', 'titulo', 'cliente', 'seccion', 'tipo_accion', 'usuario')
	list_filter = ('seccion', 'tipo_accion', 'creado_en')
	search_fields = ('titulo', 'descripcion', 'referencia', 'cliente__nombre', 'cliente__nit')
	date_hierarchy = 'creado_en'
	readonly_fields = tuple(field.name for field in EntradaHistorial._meta.fields)

	def has_add_permission(self, request):
		return False

	def has_change_permission(self, request, obj=None):
		return False

	def has_delete_permission(self, request, obj=None):
		return False
