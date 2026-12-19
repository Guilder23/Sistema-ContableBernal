from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, IntegerField, Prefetch, Q, Sum, Value, When
from django.http import HttpResponseForbidden
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.clientes.models import Cliente
from apps.clientes.permissions import puede_gestionar_clientes, solo_gestores_clientes
from apps.historial.models import EntradaHistorial
from apps.historial.services import registrar_historial

from .models import (
	CobroHonorario,
	DetalleCobroHonorario,
	PagoHonorario,
	SERVICIOS_RECURRENTES,
	TarifaCliente,
)
from .services import MESES_NOMBRES, PERIODOS_COBRABLES, generar_cobro_periodo

TARIFAS_RECURRENTES = (
	'monto_mensual_sin_movimiento',
	'monto_mensual_con_movimiento',
	'monto_trimestral_sin_f110',
	'monto_trimestral_con_f110',
	'monto_anual_sin_movimiento',
	'monto_anual_con_movimiento',
	'monto_anual_auditoria',
)


def _volver(request, default_url='honorarios:index', cliente_id=None):
	destino = request.POST.get('volver', '')
	if url_has_allowed_host_and_scheme(
		destino,
		allowed_hosts={request.get_host()},
		require_https=request.is_secure(),
	):
		return redirect(destino)
	if cliente_id:
		return redirect(f"{reverse('clientes:detalle', args=[cliente_id])}#tab-honorarios")
	return redirect(default_url)


def _leer_monto_tarifa(request, campo):
	try:
		monto = Decimal(request.POST.get(campo, '0').strip() or '0')
	except (InvalidOperation, AttributeError):
		raise ValueError(f'El monto de {campo.replace("_", " ")} no es válido.') from None
	if not monto.is_finite() or monto < Decimal('0.00'):
		raise ValueError(f'El monto de {campo.replace("_", " ")} debe ser igual o mayor a cero.')
	return monto


@login_required
def index(request):
	puede_gestionar = puede_gestionar_clientes(request.user)
	hoy = timezone.localdate()

	busqueda = request.GET.get('q', '').strip()
	estado_filtro = request.GET.get('estado', '').strip()
	cliente_filtro = request.GET.get('cliente', '').strip()
	anio_filtro = request.GET.get('anio', str(hoy.year)).strip()
	tipo_ingreso_filtro = request.GET.get('tipo_ingreso', '').strip()

	cobros = (
		CobroHonorario.objects.select_related('cliente', 'generado_por')
		.prefetch_related(
			Prefetch(
				'pagos',
				queryset=PagoHonorario.objects.select_related('registrado_por').order_by('-fecha_pago', '-creado_en'),
			),
			'detalles',
			'obligaciones__tipo',
		)
		.all()
		.annotate(
			nit_ultimo_digito=Case(
				*(
					When(cliente__nit__regex=rf'{digito}[^0-9]*$', then=Value(digito))
					for digito in range(10)
				),
				default=Value(10),
				output_field=IntegerField(),
			)
		)
		.order_by('nit_ultimo_digito', '-anio', '-periodo_numero', 'cliente__nombre')
	)

	if busqueda:
		cobros = cobros.filter(
			Q(cliente__nombre__icontains=busqueda)
			| Q(cliente__nit__icontains=busqueda)
			| Q(concepto__icontains=busqueda)
			| Q(observaciones__icontains=busqueda)
		)
	if estado_filtro in {valor for valor, _ in CobroHonorario.Estado.choices}:
		cobros = cobros.filter(estado=estado_filtro)
	if cliente_filtro.isdigit():
		cobros = cobros.filter(cliente_id=int(cliente_filtro))
	if anio_filtro.isdigit():
		cobros = cobros.filter(anio=int(anio_filtro))
	if tipo_ingreso_filtro in {valor for valor, _ in CobroHonorario.TipoIngreso.choices}:
		cobros = cobros.filter(tipo_ingreso=tipo_ingreso_filtro)

	# Totales para KPI resumen
	total_facturado = sum((c.monto_total for c in cobros), Decimal('0.00'))
	total_cobrado = sum((c.monto_pagado for c in cobros), Decimal('0.00'))
	total_pendiente = sum((c.saldo_pendiente for c in cobros), Decimal('0.00'))
	total_cobrado_recurrente = sum(
		(c.monto_pagado for c in cobros if c.tipo_ingreso == CobroHonorario.TipoIngreso.RECURRENTE),
		Decimal('0.00'),
	)
	total_cobrado_extraordinario = sum(
		(c.monto_pagado for c in cobros if c.tipo_ingreso == CobroHonorario.TipoIngreso.EXTRAORDINARIO),
		Decimal('0.00'),
	)

	paginador = Paginator(cobros, 25)
	query_params = request.GET.copy()
	query_params.pop('page', None)
	page_obj = paginador.get_page(request.GET.get('page'))

	clientes_activos = Cliente.objects.filter(estado=Cliente.Estado.ACTIVO).order_by('nombre')

	meses_opciones = [(i + 1, nombre) for i, nombre in enumerate(MESES_NOMBRES)]

	return render(request, 'honorarios/honorarios.html', {
		'cobros': page_obj.object_list,
		'page_obj': page_obj,
		'total_cobros': paginador.count,
		'total_facturado': total_facturado,
		'total_cobrado': total_cobrado,
		'total_pendiente': total_pendiente,
		'total_cobrado_recurrente': total_cobrado_recurrente,
		'total_cobrado_extraordinario': total_cobrado_extraordinario,
		'query_string': query_params.urlencode(),
		'busqueda': busqueda,
		'estado_filtro': estado_filtro,
		'tipo_ingreso_filtro': tipo_ingreso_filtro,
		'cliente_filtro': cliente_filtro,
		'anio_filtro': anio_filtro,
		'estados': CobroHonorario.Estado.choices,
		'tipos_ingreso': CobroHonorario.TipoIngreso.choices,
		'servicios_cobro': tuple(
			choice for choice in DetalleCobroHonorario.TipoServicio.choices
			if choice[0] not in SERVICIOS_RECURRENTES
		),
		'clientes': clientes_activos,
		'meses_opciones': meses_opciones,
		'periodos_cobrables': (
			(CobroHonorario.Periodicidad.MENSUAL, 'Mensual'),
			(CobroHonorario.Periodicidad.TRIMESTRAL, 'Trimestral'),
			(CobroHonorario.Periodicidad.ANUAL, 'Anual'),
		),
		'puede_gestionar': puede_gestionar,
		'hoy': hoy,
		'volver': request.get_full_path(),
	})


@solo_gestores_clientes
@require_POST
def guardar_tarifa(request, cliente_id):
	cliente = get_object_or_404(Cliente, pk=cliente_id)
	try:
		valores = {campo: _leer_monto_tarifa(request, campo) for campo in TARIFAS_RECURRENTES}
		valores['extra_seprec'] = (
			_leer_monto_tarifa(request, 'extra_seprec')
			if cliente.tiene_seprec else Decimal('0.00')
		)
	except ValueError as error:
		messages.error(request, str(error))
		return _volver(request, cliente_id=cliente.pk)

	tarifa, _ = TarifaCliente.objects.get_or_create(cliente=cliente)
	for campo, valor in valores.items():
		setattr(tarifa, campo, valor)
	tarifa.observaciones = request.POST.get('observaciones', '').strip()
	tarifa.save()

	descripcion_tarifas = ' · '.join(
		f'{campo.replace("monto_", "").replace("_", " ")}: Bs {valor}'
		for campo, valor in valores.items()
	)
	registrar_historial(
		cliente=cliente,
		usuario=request.user,
		tipo_accion=EntradaHistorial.TipoAccion.PAGO,
		seccion=EntradaHistorial.Seccion.HONORARIOS,
		titulo='Tarifas de honorarios actualizadas',
		descripcion=descripcion_tarifas,
	)
	messages.success(request, f'Tarifas de honorarios de {cliente.nombre} guardadas exitosamente.')

	return _volver(request, cliente_id=cliente.pk)


@solo_gestores_clientes
@require_POST
def generar_cobro_recurrente(request):
	try:
		anio = int(request.POST.get('anio', timezone.localdate().year))
		periodo_tipo = request.POST.get('periodo_tipo', '')
		periodo_numero = int(request.POST.get('periodo_numero', '0'))
		modalidad = request.POST.get('modalidad', '')
		cliente_id = int(request.POST.get('cliente_id', ''))
	except (TypeError, ValueError):
		messages.error(request, 'Cliente, año o período no válidos.')
		return _volver(request)

	if periodo_tipo not in PERIODOS_COBRABLES:
		messages.error(request, 'Selecciona una periodicidad válida.')
		return _volver(request)
	cliente = get_object_or_404(
		Cliente,
		pk=cliente_id,
		estado=Cliente.Estado.ACTIVO,
	)
	try:
		cobro, creado = generar_cobro_periodo(
			cliente=cliente,
			periodo_tipo=periodo_tipo,
			anio=anio,
			periodo_numero=periodo_numero,
			modalidad=modalidad,
			usuario=request.user,
		)
	except ValueError as error:
		messages.error(request, str(error))
		return _volver(request, cliente_id=cliente.pk)

	if creado:
		messages.success(
			request,
			f'Se generó el cobro {cobro.concepto} por Bs {cobro.monto_total}.',
		)
	else:
		messages.info(
			request,
			f'Ya existe un cobro para {cliente.nombre} en ese período; se conservó el cobro existente.',
		)
	return _volver(request, cliente_id=cliente.pk)


@solo_gestores_clientes
@require_POST
def registrar_pago(request):
	cobro_id = request.POST.get('cobro_id')
	cobro = get_object_or_404(CobroHonorario, pk=cobro_id)

	try:
		monto = Decimal(request.POST.get('monto', '0') or '0')
		if monto <= Decimal('0.00'):
			messages.error(request, 'El monto del pago debe ser mayor a 0.')
			return _volver(request, cliente_id=cobro.cliente.pk)

		fecha_pago = parse_date(request.POST.get('fecha_pago', '')) or timezone.localdate()
		numero_recibo = request.POST.get('numero_recibo', '').strip()
		metodo_pago = request.POST.get('metodo_pago', PagoHonorario.MetodoPago.EFECTIVO)
		comprobante = request.FILES.get('comprobante')
		observaciones = request.POST.get('observaciones', '').strip()

		with transaction.atomic():
			cobro = CobroHonorario.objects.select_for_update().select_related('cliente').get(pk=cobro.pk)
			if cobro.estado == CobroHonorario.Estado.CANCELADO:
				messages.error(request, 'No se pueden registrar pagos en una cuenta anulada.')
				return _volver(request, cliente_id=cobro.cliente.pk)
			if monto > cobro.saldo_pendiente:
				messages.error(request, f'El abono no puede superar el saldo pendiente de Bs {cobro.saldo_pendiente}.')
				return _volver(request, cliente_id=cobro.cliente.pk)
			pago = PagoHonorario.objects.create(
				cobro=cobro,
				monto=monto,
				fecha_pago=fecha_pago,
				numero_recibo=numero_recibo,
				metodo_pago=metodo_pago,
				comprobante=comprobante,
				observaciones=observaciones,
				registrado_por=request.user,
			)

			registrar_historial(
				cliente=cobro.cliente,
				usuario=request.user,
				tipo_accion=EntradaHistorial.TipoAccion.PAGO,
				seccion=EntradaHistorial.Seccion.INGRESOS,
				titulo=f'Pago registrado: Bs {monto}',
				descripcion=f'Recibo: {numero_recibo or "S/N"} · Concepto: {cobro.concepto} · Método: {pago.get_metodo_pago_display()}',
			)

		messages.success(request, f'Pago de Bs {monto} registrado exitosamente para {cobro.cliente.nombre}.')
	except Exception as e:
		messages.error(request, f'Error al registrar el pago: {e}')

	return _volver(request, cliente_id=cobro.cliente.pk)


@solo_gestores_clientes
@require_POST
def crear_cobro_manual(request):
	cliente_id = request.POST.get('cliente_id')
	cliente = get_object_or_404(Cliente, pk=cliente_id)

	try:
		concepto = request.POST.get('concepto', '').strip()
		monto_total = Decimal(request.POST.get('monto_total', '0') or '0')
		fecha_vencimiento = parse_date(request.POST.get('fecha_vencimiento', ''))
		tipo_servicio = request.POST.get('tipo_servicio', DetalleCobroHonorario.TipoServicio.TRAMITE)
		observaciones = request.POST.get('observaciones', '').strip()

		if not concepto or not monto_total.is_finite() or monto_total <= Decimal('0.00'):
			messages.error(request, 'El concepto y un monto válido son obligatorios.')
			return _volver(request, cliente_id=cliente.pk)
		if tipo_servicio not in {value for value, _ in DetalleCobroHonorario.TipoServicio.choices}:
			messages.error(request, 'Selecciona un tipo de servicio válido.')
			return _volver(request, cliente_id=cliente.pk)
		if tipo_servicio in SERVICIOS_RECURRENTES:
			messages.error(request, 'Los cobros extraordinarios requieren un servicio puntual.')
			return _volver(request, cliente_id=cliente.pk)

		hoy = timezone.localdate()
		with transaction.atomic():
			cobro = CobroHonorario.objects.create(
				cliente=cliente,
				periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
				tipo_ingreso=CobroHonorario.TipoIngreso.EXTRAORDINARIO,
				anio=hoy.year,
				periodo_numero=hoy.month,
				concepto=concepto,
				monto_base=monto_total,
				monto_extras=Decimal('0.00'),
				monto_total=monto_total,
				fecha_vencimiento=fecha_vencimiento or hoy,
				observaciones=observaciones,
				generado_por=request.user,
			)
			DetalleCobroHonorario.objects.create(
				cobro=cobro,
				tipo_servicio=tipo_servicio,
				concepto=concepto,
				monto=monto_total,
			)

		registrar_historial(
			cliente=cliente,
			usuario=request.user,
			tipo_accion=EntradaHistorial.TipoAccion.PAGO,
			seccion=EntradaHistorial.Seccion.HONORARIOS,
			titulo=f"Cobro {cobro.get_tipo_ingreso_display().lower()} generado: Bs {monto_total}",
			descripcion=f'Concepto: {concepto}',
		)

		messages.success(request, f'Cobro generado correctamente para {cliente.nombre}.')
	except Exception as e:
		messages.error(request, f'Error al generar cobro: {e}')

	return _volver(request, cliente_id=cliente.pk)
