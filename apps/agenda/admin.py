from django.contrib import admin

from .models import EventoAgenda, GoogleCalendarCredential


@admin.register(EventoAgenda)
class EventoAgendaAdmin(admin.ModelAdmin):
	list_display = ('fecha', 'hora_inicio', 'titulo', 'tipo', 'cliente', 'responsable', 'estado')
	list_filter = ('tipo', 'estado', 'fecha')
	search_fields = ('titulo', 'lugar', 'cliente__nombre', 'responsable__username')
	date_hierarchy = 'fecha'


@admin.register(GoogleCalendarCredential)
class GoogleCalendarCredentialAdmin(admin.ModelAdmin):
	list_display = ('singleton', 'estado_token', 'conectado_en')
	readonly_fields = ('singleton', 'estado_token', 'conectado_en')
	fields = ('singleton', 'estado_token', 'conectado_en')

	@admin.display(description='Estado de conexión')
	def estado_token(self, obj):
		return 'Configurado' if obj.refresh_token_encrypted else 'Sin configurar'

	def has_add_permission(self, request):
		return False

	def has_delete_permission(self, request, obj=None):
		return False
