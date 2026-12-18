from django.contrib import admin

from .models import ArchivoRequerimiento, ComentarioRequerimiento, Requerimiento


class ComentarioRequerimientoInline(admin.TabularInline):
	model = ComentarioRequerimiento
	extra = 0
	readonly_fields = ('creado_en',)


class ArchivoRequerimientoInline(admin.TabularInline):
	model = ArchivoRequerimiento
	extra = 0
	readonly_fields = ('subido_en',)


@admin.register(Requerimiento)
class RequerimientoAdmin(admin.ModelAdmin):
	list_display = ('titulo', 'cliente', 'estado', 'prioridad', 'fecha_limite', 'responsable')
	list_filter = ('estado', 'prioridad', 'fecha_limite')
	search_fields = ('titulo', 'descripcion', 'cliente__nombre', 'cliente__nit')
	readonly_fields = ('creado_en', 'actualizado_en', 'terminado_en')
	date_hierarchy = 'creado_en'
	inlines = (ComentarioRequerimientoInline, ArchivoRequerimientoInline)


@admin.register(ComentarioRequerimiento)
class ComentarioRequerimientoAdmin(admin.ModelAdmin):
	list_display = ('requerimiento', 'autor', 'creado_en')
	search_fields = ('texto', 'requerimiento__titulo', 'requerimiento__cliente__nombre')
	readonly_fields = ('creado_en',)


@admin.register(ArchivoRequerimiento)
class ArchivoRequerimientoAdmin(admin.ModelAdmin):
	list_display = ('nombre', 'requerimiento', 'subido_por', 'subido_en')
	search_fields = ('nombre', 'requerimiento__titulo', 'requerimiento__cliente__nombre')
	readonly_fields = ('subido_en',)
