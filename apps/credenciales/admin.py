from django.contrib import admin

from .models import Credencial


@admin.register(Credencial)
class CredencialAdmin(admin.ModelAdmin):
	list_display = ('cliente', 'nombre_sistema', 'usuario', 'url', 'actualizado_en')
	list_filter = ('sistema',)
	search_fields = ('cliente__nombre', 'cliente__nit', 'usuario', 'sistema_personalizado')
	readonly_fields = ('creado_por', 'actualizado_por', 'creado_en', 'actualizado_en')
	fields = (
		'cliente',
		'sistema',
		'sistema_personalizado',
		'usuario',
		'url',
		'observaciones',
		'creado_por',
		'actualizado_por',
		'creado_en',
		'actualizado_en',
	)

	def has_add_permission(self, request):
		return False

	def has_delete_permission(self, request, obj=None):
		return False

	def save_model(self, request, obj, form, change):
		if change:
			obj.actualizado_por = request.user
		else:
			obj.creado_por = request.user
			obj.actualizado_por = request.user
		super().save_model(request, obj, form, change)
