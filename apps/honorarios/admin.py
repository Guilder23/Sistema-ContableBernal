from django.contrib import admin

from .models import (
	CobroHonorario,
	DetalleCobroHonorario,
	PagoHonorario,
	ReciboIngreso,
	TarifaCliente,
)


@admin.register(TarifaCliente)
class TarifaClienteAdmin(admin.ModelAdmin):
	list_display = ('cliente', 'monto_mensual_sin_movimiento', 'monto_mensual_con_movimiento', 'actualizado_en')
	search_fields = ('cliente__nombre', 'cliente__nit')
	readonly_fields = ('actualizado_en',)


@admin.register(CobroHonorario)
class CobroHonorarioAdmin(admin.ModelAdmin):
	list_display = ('cliente', 'concepto', 'periodo_tipo', 'anio', 'periodo_numero', 'monto_total', 'estado')
	list_filter = ('periodo_tipo', 'tipo_ingreso', 'estado', 'anio')
	search_fields = ('cliente__nombre', 'cliente__nit', 'concepto')
	readonly_fields = ('generado_por', 'creado_en', 'actualizado_en')

	def save_model(self, request, obj, form, change):
		if not obj.generado_por_id:
			obj.generado_por = request.user
		super().save_model(request, obj, form, change)


@admin.register(DetalleCobroHonorario)
class DetalleCobroHonorarioAdmin(admin.ModelAdmin):
	list_display = ('cobro', 'tipo_servicio', 'concepto', 'monto')
	list_filter = ('tipo_servicio',)
	search_fields = ('cobro__cliente__nombre', 'cobro__concepto', 'concepto')


@admin.register(PagoHonorario)
class PagoHonorarioAdmin(admin.ModelAdmin):
	list_display = ('cobro', 'fecha_pago', 'monto', 'metodo_pago', 'numero_recibo', 'registrado_por')
	list_filter = ('metodo_pago', 'fecha_pago')
	search_fields = ('cobro__cliente__nombre', 'cobro__concepto', 'numero_recibo')
	readonly_fields = ('registrado_por', 'creado_en')

	def save_model(self, request, obj, form, change):
		if not obj.registrado_por_id:
			obj.registrado_por = request.user
		super().save_model(request, obj, form, change)

	def delete_model(self, request, obj):
		obj.delete()

	def delete_queryset(self, request, queryset):
		cobro_ids = set(queryset.values_list('cobro_id', flat=True))
		queryset.delete()
		for cobro in CobroHonorario.objects.filter(pk__in=cobro_ids):
			cobro.actualizar_estado()


class PagoHonorarioInline(admin.TabularInline):
	model = PagoHonorario
	extra = 0
	readonly_fields = ('creado_en',)


@admin.register(ReciboIngreso)
class ReciboIngresoAdmin(admin.ModelAdmin):
	list_display = ('numero_recibo', 'cliente', 'fecha_pago', 'metodo_pago', 'monto_total', 'registrado_por')
	list_filter = ('metodo_pago', 'fecha_pago')
	search_fields = ('numero_recibo', 'cliente__nombre', 'cliente__nit')
	readonly_fields = ('registrado_por', 'creado_en', 'monto_total')
	inlines = (PagoHonorarioInline,)

	@admin.display(description='Monto total')
	def monto_total(self, obj):
		return obj.monto_total

	def save_model(self, request, obj, form, change):
		if not obj.registrado_por_id:
			obj.registrado_por = request.user
		super().save_model(request, obj, form, change)
