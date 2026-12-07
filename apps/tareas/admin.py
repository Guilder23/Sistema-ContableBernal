from django.contrib import admin

from .models import Tarea


@admin.register(Tarea)
class TareaAdmin(admin.ModelAdmin):
	exclude = ('responsable', 'asignada_por', 'observaciones')
	list_display = ('obligacion', 'prioridad', 'actualizada_en')
	list_filter = ('prioridad', 'obligacion__estado', 'obligacion__tipo__periodicidad')
	search_fields = ('obligacion__cliente__nombre', 'obligacion__tipo__nombre')
