from django.contrib import admin

from .models import PagoHonorario


@admin.register(PagoHonorario)
class PagoHonorarioAdmin(admin.ModelAdmin):
	list_display = ('cobro', 'fecha_pago', 'monto', 'metodo_pago', 'numero_recibo', 'registrado_por')
	list_filter = ('metodo_pago', 'fecha_pago')
	search_fields = ('cobro__cliente__nombre', 'cobro__concepto', 'numero_recibo')
	readonly_fields = ('creado_en',)
