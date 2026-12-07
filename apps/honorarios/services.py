from datetime import date
from decimal import Decimal

from django.db import transaction

from apps.historial.models import EntradaHistorial
from apps.historial.services import registrar_historial

from .models import CobroHonorario, DetalleCobroHonorario, TarifaCliente

MESES_NOMBRES = (
	'Enero', 'Febrero', 'Marzo', 'Abril', 'Mayo', 'Junio',
	'Julio', 'Agosto', 'Septiembre', 'Octubre', 'Noviembre', 'Diciembre',
)
TARIFAS_POR_MODALIDAD = {
	(CobroHonorario.Periodicidad.MENSUAL, CobroHonorario.Modalidad.SIN_MOVIMIENTO): 'monto_mensual_sin_movimiento',
	(CobroHonorario.Periodicidad.MENSUAL, CobroHonorario.Modalidad.CON_MOVIMIENTO): 'monto_mensual_con_movimiento',
	(CobroHonorario.Periodicidad.TRIMESTRAL, CobroHonorario.Modalidad.SIN_F110): 'monto_trimestral_sin_f110',
	(CobroHonorario.Periodicidad.TRIMESTRAL, CobroHonorario.Modalidad.CON_F110): 'monto_trimestral_con_f110',
	(CobroHonorario.Periodicidad.ANUAL, CobroHonorario.Modalidad.SIN_MOVIMIENTO): 'monto_anual_sin_movimiento',
	(CobroHonorario.Periodicidad.ANUAL, CobroHonorario.Modalidad.CON_MOVIMIENTO): 'monto_anual_con_movimiento',
	(CobroHonorario.Periodicidad.ANUAL, CobroHonorario.Modalidad.AUDITORIA): 'monto_anual_auditoria',
}
PERIODOS_COBRABLES = {
	CobroHonorario.Periodicidad.MENSUAL: range(1, 13),
	CobroHonorario.Periodicidad.TRIMESTRAL: range(1, 5),
	CobroHonorario.Periodicidad.ANUAL: range(0, 1),
}


def _vincular_obligaciones(cobro):
	from apps.obligaciones.models import Obligacion

	Obligacion.objects.filter(
		cliente_id=cobro.cliente_id,
		anio=cobro.anio,
		periodo_numero=cobro.periodo_numero,
		tipo__periodicidad=cobro.periodo_tipo,
	).update(cobro=cobro)


def _guardar_detalles_recurrentes(cobro, monto_base, monto_seprec):
	if monto_base > Decimal('0.00'):
		DetalleCobroHonorario.objects.create(
			cobro=cobro,
			tipo_servicio=DetalleCobroHonorario.TipoServicio.HONORARIO,
			concepto=f'Honorario contable · {cobro.get_modalidad_display()}',
			monto=monto_base,
		)
	if monto_seprec > Decimal('0.00'):
		DetalleCobroHonorario.objects.create(
			cobro=cobro,
			tipo_servicio=DetalleCobroHonorario.TipoServicio.SEPREC,
			concepto='SEPREC anual',
			monto=monto_seprec,
		)


@transaction.atomic
def generar_cobro_periodo(cliente, periodo_tipo, anio, periodo_numero, modalidad, usuario=None):
	if periodo_tipo not in PERIODOS_COBRABLES:
		raise ValueError('Solo se pueden generar honorarios mensuales, trimestrales o anuales.')
	try:
		anio = int(anio)
		periodo_numero = int(periodo_numero)
	except (TypeError, ValueError):
		raise ValueError('El año o período indicado no es válido.') from None
	if not 2000 <= anio <= 2200:
		raise ValueError('El año debe estar entre 2000 y 2200.')
	if periodo_numero not in PERIODOS_COBRABLES[periodo_tipo]:
		raise ValueError('El número de período no es válido para la periodicidad seleccionada.')

	cobro_existente = CobroHonorario.objects.filter(
		cliente=cliente,
		periodo_tipo=periodo_tipo,
		anio=anio,
		periodo_numero=periodo_numero,
	).first()
	if cobro_existente:
		_vincular_obligaciones(cobro_existente)
		return cobro_existente, False
	if (periodo_tipo, modalidad) not in TARIFAS_POR_MODALIDAD:
		raise ValueError('La modalidad seleccionada no corresponde a la periodicidad.')

	tarifa = TarifaCliente.objects.filter(cliente=cliente).first()
	if tarifa is None:
		raise ValueError('Configura primero las tarifas del cliente.')

	if periodo_tipo == CobroHonorario.Periodicidad.MENSUAL:
		periodo = f'{MESES_NOMBRES[periodo_numero - 1]} {anio}'
		fecha_vencimiento = date(anio, periodo_numero, 28)
	elif periodo_tipo == CobroHonorario.Periodicidad.TRIMESTRAL:
		periodo = f'{periodo_numero}.er trimestre {anio}'
		fecha_vencimiento = None
	else:
		periodo = f'Ejercicio fiscal {anio}'
		fecha_vencimiento = None

	monto_base = getattr(tarifa, TARIFAS_POR_MODALIDAD[(periodo_tipo, modalidad)])
	monto_extras = (
		tarifa.extra_seprec
		if periodo_tipo == CobroHonorario.Periodicidad.ANUAL and cliente.tiene_seprec
		else Decimal('0.00')
	)
	monto_total = monto_base + monto_extras
	if monto_total <= Decimal('0.00'):
		raise ValueError('La tarifa seleccionada no tiene un monto mayor a cero.')
	modalidad_etiqueta = CobroHonorario.Modalidad(modalidad).label

	cobro, creado = CobroHonorario.objects.get_or_create(
		cliente=cliente,
		periodo_tipo=periodo_tipo,
		anio=anio,
		periodo_numero=periodo_numero,
		defaults={
			'concepto': f'Honorarios contables - {periodo} ({modalidad_etiqueta})',
			'monto_base': monto_base,
			'monto_extras': monto_extras,
			'monto_total': monto_total,
			'fecha_vencimiento': fecha_vencimiento,
			'generado_por': usuario if getattr(usuario, 'is_authenticated', False) else None,
			'modalidad': modalidad,
		},
	)
	_vincular_obligaciones(cobro)
	if creado:
		cobro.tipo_ingreso = CobroHonorario.TipoIngreso.RECURRENTE
		cobro.save(update_fields=('tipo_ingreso', 'actualizado_en'))
		_guardar_detalles_recurrentes(cobro, monto_base, monto_extras)
		registrar_historial(
			cliente=cliente,
			usuario=usuario,
			tipo_accion=EntradaHistorial.TipoAccion.PAGO,
			seccion=EntradaHistorial.Seccion.HONORARIOS,
			titulo=f'Cobro de honorarios generado: {periodo}',
			descripcion=f'{modalidad_etiqueta} · Monto total a cobrar: Bs {monto_total}',
		)
	return cobro, creado
