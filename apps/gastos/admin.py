from decimal import Decimal

from django import forms
from django.contrib import admin
from django.core.exceptions import ValidationError
from django.db.models import Sum

from .models import RecuperacionGasto, RegistroFinanciero


@admin.register(RegistroFinanciero)
class RegistroFinancieroAdmin(admin.ModelAdmin):
	list_display = ('fecha', 'concepto', 'tipo', 'categoria', 'monto', 'estado_pago', 'recuperable', 'cliente')
	list_filter = ('tipo', 'categoria', 'periodicidad', 'estado_pago', 'recuperable', 'estado_recuperacion')
	search_fields = ('concepto', 'proveedor', 'comprobante', 'cliente__nombre', 'cliente__razon_social')
	date_hierarchy = 'fecha'
	readonly_fields = ('creado_por', 'creado_en', 'actualizado_en')

	def save_model(self, request, obj, form, change):
		if not obj.creado_por_id:
			obj.creado_por = request.user
		super().save_model(request, obj, form, change)


class RecuperacionGastoAdminForm(forms.ModelForm):
	class Meta:
		model = RecuperacionGasto
		fields = '__all__'

	def clean(self):
		cleaned_data = super().clean()
		registro = cleaned_data.get('registro')
		monto = cleaned_data.get('monto')
		if not registro or monto is None:
			return cleaned_data
		if not registro.recuperable:
			raise ValidationError('Solo se puede recuperar un gasto marcado como recuperable.')
		otras_recuperaciones = registro.recuperaciones.exclude(pk=self.instance.pk)
		total = otras_recuperaciones.aggregate(total=Sum('monto'))['total'] or Decimal('0.00')
		if total + monto > registro.monto:
			self.add_error('monto', 'El monto supera el saldo pendiente de recuperar.')
		return cleaned_data


@admin.register(RecuperacionGasto)
class RecuperacionGastoAdmin(admin.ModelAdmin):
	form = RecuperacionGastoAdminForm
	list_display = ('registro', 'fecha', 'monto', 'comprobante', 'registrado_por')
	list_filter = ('fecha',)
	search_fields = ('registro__concepto', 'registro__cliente__nombre', 'comprobante')
	readonly_fields = ('registrado_por', 'creado_en')
	date_hierarchy = 'fecha'

	def save_model(self, request, obj, form, change):
		registros_afectados = {obj.registro_id}
		if change:
			registro_anterior = RecuperacionGasto.objects.only('registro_id').get(pk=obj.pk)
			registros_afectados.add(registro_anterior.registro_id)
		if not obj.registrado_por_id:
			obj.registrado_por = request.user
		super().save_model(request, obj, form, change)
		self._actualizar_estado_registros(registros_afectados)

	def delete_model(self, request, obj):
		registro_id = obj.registro_id
		super().delete_model(request, obj)
		self._actualizar_estado_registros({registro_id})

	def delete_queryset(self, request, queryset):
		registro_ids = set(queryset.values_list('registro_id', flat=True))
		queryset.delete()
		self._actualizar_estado_registros(registro_ids)

	@staticmethod
	def _actualizar_estado_registros(registro_ids):
		for registro in RegistroFinanciero.objects.filter(pk__in=registro_ids):
			registro.estado_recuperacion = (
				RegistroFinanciero.EstadoRecuperacion.RECUPERADO
				if registro.monto_recuperado >= registro.monto
				else RegistroFinanciero.EstadoRecuperacion.PENDIENTE
			)
			registro.save(update_fields=('estado_recuperacion', 'actualizado_en'))
