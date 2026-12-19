from decimal import Decimal

from django.conf import settings
from django.db import models


class TarifaCliente(models.Model):
	cliente = models.OneToOneField(
		'clientes.Cliente',
		on_delete=models.CASCADE,
		related_name='tarifa',
	)
	monto_mensual_sin_movimiento = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_mensual_con_movimiento = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_trimestral_sin_f110 = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_trimestral_con_f110 = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_anual_sin_movimiento = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_anual_con_movimiento = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_anual_auditoria = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

	extra_seprec = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

	observaciones = models.TextField(blank=True)
	actualizado_en = models.DateTimeField(auto_now=True)

	class Meta:
		verbose_name = 'tarifa de cliente'
		verbose_name_plural = 'tarifas de clientes'

	def __str__(self):
		return f'Tarifa de {self.cliente.nombre}'


class CobroHonorario(models.Model):
	class TipoIngreso(models.TextChoices):
		RECURRENTE = 'recurrente', 'Recurrente'
		EXTRAORDINARIO = 'extraordinario', 'Extraordinario'

	class Estado(models.TextChoices):
		PENDIENTE = 'pendiente', 'Pendiente'
		PARCIAL = 'parcial', 'Pago Parcial'
		PAGADO = 'pagado', 'Pagado'
		CANCELADO = 'cancelado', 'Anulado / Cancelado'

	class Periodicidad(models.TextChoices):
		MENSUAL = 'mensual', 'Mensual'
		BIMENSUAL = 'bimensual', 'Bimensual'
		TRIMESTRAL = 'trimestral', 'Trimestral'
		SEMESTRAL = 'semestral', 'Semestral'
		ANUAL = 'anual', 'Anual'
		EXTRA = 'extra', 'Servicio Extraordinario'

	class Modalidad(models.TextChoices):
		SIN_MOVIMIENTO = 'sin_movimiento', 'S/M · Sin movimiento'
		CON_MOVIMIENTO = 'con_movimiento', 'C/M · Con movimiento'
		SIN_F110 = 'sin_f110', 'S/F-110 · Sin formulario F-110'
		CON_F110 = 'con_f110', 'C/F-110 · Con formulario F-110'
		AUDITORIA = 'auditoria', 'C/Auditoría · Con auditoría'

	cliente = models.ForeignKey(
		'clientes.Cliente',
		on_delete=models.CASCADE,
		related_name='cobros_honorarios',
	)
	periodo_tipo = models.CharField(
		max_length=15,
		choices=Periodicidad.choices,
		default=Periodicidad.MENSUAL,
	)
	tipo_ingreso = models.CharField(
		max_length=16,
		choices=TipoIngreso.choices,
		default=TipoIngreso.RECURRENTE,
	)
	anio = models.PositiveSmallIntegerField()
	periodo_numero = models.PositiveSmallIntegerField(
		default=0,
		help_text='Mes (1-12), bimestre (1-6), trimestre (1-4), semestre (1-2) o 0 para año',
	)
	modalidad = models.CharField(max_length=20, choices=Modalidad.choices, blank=True, default='')

	concepto = models.CharField(max_length=200)
	monto_base = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_extras = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))
	monto_total = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal('0.00'))

	estado = models.CharField(max_length=15, choices=Estado.choices, default=Estado.PENDIENTE)
	fecha_vencimiento = models.DateField(null=True, blank=True)
	observaciones = models.TextField(blank=True)

	generado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		null=True,
		blank=True,
		on_delete=models.SET_NULL,
		related_name='honorarios_generados',
	)
	creado_en = models.DateTimeField(auto_now_add=True)
	actualizado_en = models.DateTimeField(auto_now=True)

	class Meta:
		ordering = ('-anio', '-periodo_numero', 'cliente__nombre')
		verbose_name = 'cobro de honorario'
		verbose_name_plural = 'cobros de honorarios'
		constraints = [
			models.UniqueConstraint(
				fields=('cliente', 'periodo_tipo', 'anio', 'periodo_numero'),
				condition=~models.Q(periodo_tipo='extra'),
				name='cobro_recurrente_cliente_periodo_unico',
			),
		]

	@property
	def monto_pagado(self):
		total = sum((pago.monto for pago in self.pagos.all()), Decimal('0.00'))
		return total

	@property
	def saldo_pendiente(self):
		saldo = self.monto_total - self.monto_pagado
		return saldo if saldo > Decimal('0.00') else Decimal('0.00')

	def actualizar_estado(self):
		pagado = self.monto_pagado
		if pagado <= Decimal('0.00'):
			self.estado = self.Estado.PENDIENTE
		elif pagado >= self.monto_total:
			self.estado = self.Estado.PAGADO
		else:
			self.estado = self.Estado.PARCIAL
		self.save(update_fields=('estado', 'actualizado_en'))

	def __str__(self):
		return f'{self.cliente.nombre} - {self.concepto} (Bs {self.monto_total})'


class DetalleCobroHonorario(models.Model):
	class TipoServicio(models.TextChoices):
		HONORARIO = 'honorario', 'Honorario contable'
		SEPREC = 'seprec', 'SEPREC'
		LICENCIA = 'licencia', 'Licencia'
		TRAMITE = 'tramite', 'Trámite'
		CERTIFICADO = 'certificado', 'Certificado'
		BANCARIZACION = 'bancarizacion', 'Bancarización'
		GESTORA = 'gestora', 'Gestora'
		MINISTERIO = 'ministerio', 'Ministerio'
		CAJA = 'caja', 'Caja de Salud'
		OTRO = 'otro', 'Otros'

	cobro = models.ForeignKey(CobroHonorario, on_delete=models.CASCADE, related_name='detalles')
	tipo_servicio = models.CharField(max_length=16, choices=TipoServicio.choices)
	concepto = models.CharField(max_length=200)
	monto = models.DecimalField(max_digits=10, decimal_places=2)

	class Meta:
		ordering = ('pk',)
		verbose_name = 'detalle de honorario'
		verbose_name_plural = 'detalles de honorarios'

	def __str__(self):
		return f'{self.concepto} - Bs {self.monto}'


class PagoHonorario(models.Model):
	class MetodoPago(models.TextChoices):
		EFECTIVO = 'efectivo', 'Efectivo'
		TRANSFERENCIA = 'transferencia', 'Transferencia QR / Bancaria'
		DEPOSITO = 'deposito', 'Depósito bancario'
		CHEQUE = 'cheque', 'Cheque'
		OTRO = 'otro', 'Otro'

	cobro = models.ForeignKey(
		CobroHonorario,
		on_delete=models.CASCADE,
		related_name='pagos',
	)
	recibo = models.ForeignKey(
		'ReciboIngreso',
		null=True,
		blank=True,
		on_delete=models.SET_NULL,
		related_name='aplicaciones',
	)
	monto = models.DecimalField(max_digits=10, decimal_places=2)
	fecha_pago = models.DateField()
	numero_recibo = models.CharField(max_length=60, blank=True)
	metodo_pago = models.CharField(max_length=20, choices=MetodoPago.choices, default=MetodoPago.EFECTIVO)
	comprobante = models.FileField(upload_to='comprobantes/pagos/%Y/%m/', blank=True)
	observaciones = models.TextField(blank=True)

	registrado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		null=True,
		blank=True,
		on_delete=models.SET_NULL,
		related_name='pagos_honorarios_registrados',
	)
	creado_en = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ('-fecha_pago', '-creado_en')
		verbose_name = 'pago de honorario'
		verbose_name_plural = 'pagos de honorarios'

	def save(self, *args, **kwargs):
		super().save(*args, **kwargs)
		self.cobro.actualizar_estado()

	def delete(self, *args, **kwargs):
		cobro = self.cobro
		super().delete(*args, **kwargs)
		cobro.actualizar_estado()

	def __str__(self):
		return f'Pago Bs {self.monto} - {self.cobro.cliente.nombre} ({self.fecha_pago})'


class ReciboIngreso(models.Model):
	cliente = models.ForeignKey(
		'clientes.Cliente',
		on_delete=models.CASCADE,
		related_name='recibos_ingreso',
	)
	numero_recibo = models.CharField(max_length=60)
	fecha_pago = models.DateField()
	metodo_pago = models.CharField(
		max_length=20,
		choices=PagoHonorario.MetodoPago.choices,
		default=PagoHonorario.MetodoPago.EFECTIVO,
	)
	comprobante = models.FileField(upload_to='comprobantes/pagos/%Y/%m/', blank=True)
	observaciones = models.TextField(blank=True)
	registrado_por = models.ForeignKey(
		settings.AUTH_USER_MODEL,
		null=True,
		blank=True,
		on_delete=models.SET_NULL,
		related_name='recibos_ingreso_registrados',
	)
	creado_en = models.DateTimeField(auto_now_add=True)

	class Meta:
		ordering = ('-fecha_pago', '-creado_en')
		verbose_name = 'recibo de ingreso'
		verbose_name_plural = 'recibos de ingreso'

	@property
	def monto_total(self):
		return sum((aplicacion.monto for aplicacion in self.aplicaciones.all()), Decimal('0.00'))

	def __str__(self):
		return f'{self.numero_recibo} - {self.cliente.nombre} (Bs {self.monto_total})'


SERVICIOS_RECURRENTES = frozenset({
	DetalleCobroHonorario.TipoServicio.HONORARIO,
	DetalleCobroHonorario.TipoServicio.SEPREC,
})
