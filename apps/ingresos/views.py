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
from django.views.decorators.http import require_POST

from apps.clientes.models import Cliente
from apps.clientes.permissions import puede_gestionar_clientes
from apps.historial.models import EntradaHistorial
from apps.historial.services import registrar_historial
from apps.honorarios.models import CobroHonorario, PagoHonorario, ReciboIngreso
from apps.servicios.models import PagoServicioTramite, ServicioTramite


def _ultimo_digito_nit():
	return Case(
		*(
			When(cliente__nit__regex=rf'{digito}[^0-9]*$', then=Value(digito))
			for digito in range(10)
		),
		default=Value(10),
		output_field=IntegerField(),
	)


@login_required
def index(request):
	hoy = timezone.localdate()
	try:
		anio = int(request.GET.get('anio', hoy.year))
		if not 2000 <= anio <= 2200:
			anio = hoy.year
	except (TypeError, ValueError):
		anio = hoy.year
	busqueda = request.GET.get('q', '').strip()
	estado_filtro = request.GET.get('estado', '').strip()
	origen_filtro = request.GET.get('origen', '').strip()

	cobros = CobroHonorario.objects.select_related('cliente').prefetch_related(
		Prefetch(
			'pagos',
			queryset=PagoHonorario.objects.select_related('registrado_por').order_by('-fecha_pago', '-creado_en'),
		),
		'obligaciones__tipo',
	).filter(anio=anio)
	pagos = PagoHonorario.objects.select_related(
		'cobro', 'cobro__cliente', 'registrado_por', 'recibo',
	).prefetch_related('cobro__obligaciones__tipo').filter(
		fecha_pago__year=anio,
	)
	pagos_servicios = PagoServicioTramite.objects.select_related(
		'servicio', 'servicio__cliente', 'registrado_por',
	).filter(fecha_pago__year=anio)
	servicios = ServicioTramite.objects.prefetch_related('pagos').filter(fecha_solicitud__year=anio)
	if busqueda:
		consulta = (
			Q(concepto__icontains=busqueda)
			| Q(cliente__nombre__icontains=busqueda)
			| Q(cliente__razon_social__icontains=busqueda)
			| Q(cliente__nit__icontains=busqueda)
		)
		cobros = cobros.filter(consulta)
		pagos = pagos.filter(
			Q(cobro__concepto__icontains=busqueda)
			| Q(cobro__cliente__nombre__icontains=busqueda)
			| Q(cobro__cliente__razon_social__icontains=busqueda)
			| Q(cobro__cliente__nit__icontains=busqueda)
			| Q(numero_recibo__icontains=busqueda)
			| Q(recibo__numero_recibo__icontains=busqueda)
		)
		pagos_servicios = pagos_servicios.filter(
			Q(servicio__concepto__icontains=busqueda)
			| Q(servicio__cliente__nombre__icontains=busqueda)
			| Q(servicio__cliente__documento__icontains=busqueda)
			| Q(numero_recibo__icontains=busqueda)
		)
	if estado_filtro in {value for value, _ in CobroHonorario.Estado.choices}:
		cobros = cobros.filter(estado=estado_filtro)
		pagos = pagos.filter(cobro__estado=estado_filtro)
	if origen_filtro in {value for value, _ in CobroHonorario.Periodicidad.choices}:
		cobros = cobros.filter(periodo_tipo=origen_filtro)
		pagos = pagos.filter(cobro__periodo_tipo=origen_filtro)
	servicios = servicios.order_by('-fecha_solicitud', '-pk')

	total_ingresos_anio = (
		(pagos.aggregate(total=Sum('monto'))['total'] or Decimal('0.00'))
		+ (pagos_servicios.aggregate(total=Sum('monto'))['total'] or Decimal('0.00'))
	)
	total_ingresos_mes = PagoHonorario.objects.filter(
		fecha_pago__year=hoy.year,
		fecha_pago__month=hoy.month,
	).aggregate(total=Sum('monto'))['total'] or Decimal('0.00')
	total_ingresos_mes += PagoServicioTramite.objects.filter(
		fecha_pago__year=hoy.year,
		fecha_pago__month=hoy.month,
	).aggregate(total=Sum('monto'))['total'] or Decimal('0.00')
	total_cargos = (
		(cobros.exclude(estado=CobroHonorario.Estado.CANCELADO).aggregate(total=Sum('monto_total'))['total'] or Decimal('0.00'))
		+ (servicios.aggregate(total=Sum('monto_total'))['total'] or Decimal('0.00'))
	)
	total_pendiente = sum((
		cobro.saldo_pendiente for cobro in cobros
		if cobro.estado != CobroHonorario.Estado.CANCELADO
	), Decimal('0.00'))
	total_pendiente += sum((servicio.saldo_pendiente for servicio in servicios), Decimal('0.00'))

	pagos_individuales = pagos.filter(recibo__isnull=True)
	pagos_page = Paginator(pagos_individuales.order_by('-fecha_pago', '-creado_en'), 20).get_page(request.GET.get('page_pagos'))
	pagos_servicios_page = Paginator(pagos_servicios.order_by('-fecha_pago', '-creado_en'), 20).get_page(request.GET.get('page_pagos_servicios'))
	cobros_page = Paginator(
		cobros.annotate(nit_ultimo_digito=_ultimo_digito_nit()).order_by(
			'nit_ultimo_digito', '-anio', '-periodo_numero', 'cliente__nombre',
		),
		20,
	).get_page(request.GET.get('page_cobros'))
	recibos = ReciboIngreso.objects.filter(aplicaciones__in=pagos).distinct().prefetch_related(
		Prefetch(
			'aplicaciones',
			queryset=PagoHonorario.objects.select_related('cobro').order_by('cobro_id'),
		),
	).select_related('cliente', 'registrado_por').order_by('-fecha_pago', '-creado_en')
	recibos_page = Paginator(recibos, 20).get_page(request.GET.get('page_recibos'))

	grupos_cliente = {}
	cobros_consolidados = (
		CobroHonorario.objects.select_related('cliente')
		.prefetch_related('pagos')
		.filter(estado__in=(CobroHonorario.Estado.PENDIENTE, CobroHonorario.Estado.PARCIAL))
		.annotate(nit_ultimo_digito=_ultimo_digito_nit())
		.order_by('nit_ultimo_digito', 'cliente__nombre', '-anio', '-periodo_numero', 'pk')
	)
	if busqueda:
		cobros_consolidados = cobros_consolidados.filter(
			Q(cliente__nombre__icontains=busqueda)
			| Q(cliente__razon_social__icontains=busqueda)
			| Q(cliente__nit__icontains=busqueda)
		)
	for cobro in cobros_consolidados:
		saldo = cobro.saldo_pendiente
		if saldo <= Decimal('0.00'):
			continue
		grupo = grupos_cliente.setdefault(cobro.cliente_id, {
			'cliente': cobro.cliente,
			'cuentas': [],
			'cantidad_cobros': 0,
			'total_cargos': Decimal('0.00'),
			'total_amortizado': Decimal('0.00'),
			'saldo_pendiente': Decimal('0.00'),
		})
		grupo['cuentas'].append({'cobro': cobro, 'saldo': saldo})
		grupo['cantidad_cobros'] += 1
		grupo['total_cargos'] += cobro.monto_total
		grupo['total_amortizado'] += cobro.monto_pagado
		grupo['saldo_pendiente'] += saldo
	clientes_page = Paginator(list(grupos_cliente.values()), 20).get_page(request.GET.get('page_clientes'))

	query_params = request.GET.copy()
	for page_parameter in ('page_pagos', 'page_pagos_servicios', 'page_cobros', 'page_recibos', 'page_clientes'):
		query_params.pop(page_parameter, None)
	pagination_query_string = query_params.urlencode()
	tab_params = query_params.copy()
	tab_params.pop('vista', None)
	tab_query_string = tab_params.urlencode()
	client_tab_params = tab_params.copy()
	client_tab_params.pop('estado', None)
	client_tab_params.pop('origen', None)
	client_tab_query_string = client_tab_params.urlencode()
	vista = request.GET.get('vista', 'cuentas')
	if vista not in {'cuentas', 'clientes'}:
		vista = 'cuentas'

	return render(request, 'ingresos/ingresos.html', {
		'titulo_modulo': 'Ingresos',
		'descripcion_modulo': 'Cobros recibidos, trabajos extras y cuentas pendientes de clientes.',
		'modulo_activo': 'ingresos',
		'hoy': hoy,
		'anio': anio,
		'busqueda': busqueda,
		'estado_filtro': estado_filtro,
		'origen_filtro': origen_filtro,
		'estados': CobroHonorario.Estado.choices,
		'origenes': CobroHonorario.Periodicidad.choices,
		'metodos_pago': PagoHonorario.MetodoPago.choices,
		'pagos': pagos_page.object_list,
		'pagos_page': pagos_page,
		'pagos_individuales_count': pagos_individuales.count(),
		'pagos_servicios': pagos_servicios_page.object_list,
		'pagos_servicios_page': pagos_servicios_page,
		'cobros': cobros_page.object_list,
		'cobros_page': cobros_page,
		'recibos': recibos_page.object_list,
		'recibos_page': recibos_page,
		'total_recibos': recibos.count(),
		'clientes_consolidados': clientes_page.object_list,
		'clientes_page': clientes_page,
		'vista': vista,
		'query_string': pagination_query_string,
		'tab_query_string': tab_query_string,
		'client_tab_query_string': client_tab_query_string,
		'total_pagos': pagos.count(),
		'total_pagos_servicios': pagos_servicios.count(),
		'total_operaciones_ingreso': pagos_individuales.count() + recibos.count() + pagos_servicios.count(),
		'total_cobros': cobros.count(),
		'total_ingresos_anio': total_ingresos_anio,
		'total_ingresos_mes': total_ingresos_mes,
		'total_cargos': total_cargos,
		'total_pendiente': total_pendiente,
		'puede_gestionar': puede_gestionar_clientes(request.user),
	})


@login_required
@require_POST
def cobrar_cliente(request, cliente_id):
	cliente = get_object_or_404(Cliente, pk=cliente_id)
	puede_gestionar = puede_gestionar_clientes(request.user)
	if not puede_gestionar:
		return HttpResponseForbidden('Tu rol solo permite consultar los ingresos.')
	ids_cobros = request.POST.getlist('cobro_ids')
	try:
		if not ids_cobros:
			raise ValueError('Selecciona al menos una cuenta para cobrar.')
		if any(not valor.isdigit() for valor in ids_cobros) or len(set(ids_cobros)) != len(ids_cobros):
			raise ValueError('La selección de cuentas no es válida.')

		numero_recibo = request.POST.get('numero_recibo', '').strip()
		if not numero_recibo or len(numero_recibo) > 60:
			raise ValueError('Ingresa un número de recibo válido (máximo 60 caracteres).')
		fecha_pago = parse_date(request.POST.get('fecha_pago', ''))
		if fecha_pago is None:
			raise ValueError('Ingresa una fecha de pago válida.')
		metodo_pago = request.POST.get('metodo_pago', '')
		if metodo_pago not in {value for value, _ in PagoHonorario.MetodoPago.choices}:
			raise ValueError('Selecciona una forma de pago válida.')

		comprobante = request.FILES.get('comprobante')
		observaciones = request.POST.get('observaciones', '').strip()
		with transaction.atomic():
			cobros_seleccionados = list(
				CobroHonorario.objects.select_for_update()
				.filter(cliente=cliente, pk__in=ids_cobros)
				.exclude(estado=CobroHonorario.Estado.CANCELADO)
				.order_by('pk')
			)
			if len(cobros_seleccionados) != len(ids_cobros):
				raise ValueError('Una o más cuentas ya no están disponibles para cobrar.')

			asignaciones = []
			for cobro in cobros_seleccionados:
				saldo = cobro.saldo_pendiente
				try:
					monto = Decimal(request.POST.get(f'monto_{cobro.pk}', '0').strip())
				except (InvalidOperation, AttributeError):
					raise ValueError(f'El monto para "{cobro.concepto}" no es válido.') from None
				if (
					not monto.is_finite()
					or monto <= Decimal('0.00')
					or monto.as_tuple().exponent < -2
					or monto > Decimal('99999999.99')
				):
					raise ValueError(f'Ingresa un monto válido para "{cobro.concepto}".')
				if monto > saldo:
					raise ValueError(
						f'El abono para "{cobro.concepto}" no puede superar su saldo de Bs {saldo}.'
					)
				asignaciones.append((cobro, monto))

			recibo = ReciboIngreso.objects.create(
				cliente=cliente,
				numero_recibo=numero_recibo,
				fecha_pago=fecha_pago,
				metodo_pago=metodo_pago,
				comprobante=comprobante,
				observaciones=observaciones,
				registrado_por=request.user,
			)
			for cobro, monto in asignaciones:
				pago = PagoHonorario.objects.create(
					cobro=cobro,
					recibo=recibo,
					monto=monto,
					fecha_pago=fecha_pago,
					numero_recibo=numero_recibo,
					metodo_pago=metodo_pago,
					observaciones=observaciones,
					registrado_por=request.user,
				)
				registrar_historial(
					cliente=cliente,
					usuario=request.user,
					tipo_accion=EntradaHistorial.TipoAccion.PAGO,
					seccion=EntradaHistorial.Seccion.INGRESOS,
					titulo=f'Abono de recibo {numero_recibo}: Bs {monto}',
					descripcion=f'Concepto: {cobro.concepto} · Método: {pago.get_metodo_pago_display()}',
				)
	except ValueError as error:
		messages.error(request, str(error))
		return redirect(f"{reverse('ingresos:index')}?vista=clientes")

	messages.success(
		request,
		f'Recibo {numero_recibo} registrado por Bs {recibo.monto_total:.2f} para {cliente.nombre}.',
	)
	return redirect(f"{reverse('ingresos:index')}?vista=clientes")