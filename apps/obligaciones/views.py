from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, Count, IntegerField, Q, Value, When
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.text import slugify
from urllib.parse import urlencode
from django.views.decorators.http import require_POST

from apps.clientes.models import Cliente
from apps.clientes.permissions import puede_gestionar_clientes, solo_gestores_clientes
from apps.historial.models import EntradaHistorial
from apps.historial.services import (
	MAX_COMENTARIO_ESTADO,
	descripcion_cambio_estado,
	registrar_historial,
)
from .models import (
	PERIODOS_POR_PERIODICIDAD,
	MESES,
	ConfiguracionCliente,
	DiaNoLaborable,
	Obligacion,
	TipoObligacion,
)
from .services import generar_obligaciones


def _redirigir_cliente(cliente_id, volver=''):
    if volver:
        return redirect(volver)
    if cliente_id:
        url = f'{reverse("clientes:detalle", args=[cliente_id])}#tab-obligaciones'
        return redirect(url)
    return redirect('obligaciones:index')


def _url_periodo_cliente(cliente_id, periodicidad, anio, numero, volver=''):
    if volver:
        return volver
    return f'{reverse("obligaciones:index")}?{urlencode({"config_cliente": cliente_id})}'


def _redirigir_obligaciones(request):
    volver = request.POST.get('volver', '').strip()
    if volver and url_has_allowed_host_and_scheme(
        volver,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(volver)
    return redirect('obligaciones:index')



@login_required
def index(request):
    hoy = timezone.localdate()
    periodicidad = request.GET.get('periodicidad', '')
    periodicidades_validas = {valor for valor, _ in TipoObligacion.Periodicidad.choices}
    if periodicidad not in periodicidades_validas:
        periodicidad = ''

    anio = ''
    try:
        if request.GET.get('anio', '').strip():
            anio = int(request.GET['anio'])
        if anio and not 2000 <= anio <= 2200:
            raise ValueError
    except (TypeError, ValueError):
        anio = ''

    numero = ''
    try:
        numero_raw = request.GET.get('periodo_numero', '').strip()
        if numero_raw:
            numero = int(numero_raw)
    except (TypeError, ValueError):
        numero = ''
    maximo = len(PERIODOS_POR_PERIODICIDAD.get(periodicidad, ()))
    if periodicidad == TipoObligacion.Periodicidad.ANUAL:
        if numero != '' and numero != 0:
            numero = ''
    elif maximo:
        if numero != '' and not 1 <= numero <= maximo:
            numero = ''
    else:
        numero = ''

    obligaciones = Obligacion.objects.select_related('cliente', 'tipo', 'completada_por').annotate(
        nit_ultimo_digito=Case(
            *(
                When(cliente__nit__regex=rf'{digito}[^0-9]*$', then=Value(digito))
                for digito in range(10)
            ),
            default=Value(10),
            output_field=IntegerField(),
        )
    )
    busqueda = request.GET.get('q', '').strip()
    if busqueda:
        obligaciones = obligaciones.filter(
            Q(cliente__nombre__icontains=busqueda) | Q(cliente__nit__icontains=busqueda)
        )
    if periodicidad:
        obligaciones = obligaciones.filter(tipo__periodicidad=periodicidad)
    if anio:
        obligaciones = obligaciones.filter(anio=anio)
    if numero != '':
        obligaciones = obligaciones.filter(periodo_numero=numero)
    tipo_filtro = request.GET.get('tipo', '')
    if tipo_filtro.isdigit():
        obligaciones = obligaciones.filter(tipo_id=int(tipo_filtro))
    estado_filtro = request.GET.get('estado', '')
    estados_validos = {valor for valor, _ in Obligacion.Estado.choices}
    if estado_filtro in estados_validos:
        obligaciones = obligaciones.filter(estado=estado_filtro)

    obligaciones = obligaciones.order_by(
        'nit_ultimo_digito',
        'fecha_vencimiento',
        'cliente__nombre',
        'tipo__nombre',
    )
    query_params = request.GET.copy()
    query_params.pop('pagina', None)
    pagina = Paginator(obligaciones, 40).get_page(request.GET.get('pagina'))

    anios_disponibles = set(Obligacion.objects.values_list('anio', flat=True))
    anios_disponibles.add(hoy.year)
    if anio:
        anios_disponibles.add(anio)
    periodo_options = (('', 'Todos'),)
    if periodicidad == TipoObligacion.Periodicidad.ANUAL:
        periodo_options += ((0, 'Ejercicio fiscal'),)
    elif periodicidad in PERIODOS_POR_PERIODICIDAD:
        periodo_options += PERIODOS_POR_PERIODICIDAD[periodicidad]

    return render(request, 'obligaciones/obligaciones.html', {
        'titulo_modulo': 'Obligaciones',
        'descripcion_modulo': 'Genera y controla los vencimientos configurados en la cuenta de cada cliente.',
        'modulo_activo': 'obligaciones',
        'obligaciones': pagina.object_list,
        'page_obj': pagina,
        'query_string': query_params.urlencode(),
        'volver': request.get_full_path(),
        'tipos_filtro': TipoObligacion.objects.filter(
            Q(activa=True) | Q(obligaciones__isnull=False)
        ).distinct().order_by('nombre'),
        'clientes_generacion': Cliente.objects.filter(
            estado=Cliente.Estado.ACTIVO,
        ).order_by('nombre'),
        'periodicidades': TipoObligacion.Periodicidad.choices,
        'estados': Obligacion.Estado.choices,
        'anios_disponibles': sorted(anios_disponibles, reverse=True),
        'periodo_options': periodo_options,
        'periodicidad': periodicidad,
        'anio': anio,
        'periodo_numero': numero,
        'busqueda': busqueda,
        'tipo_filtro': tipo_filtro,
        'generacion_periodicidad': TipoObligacion.Periodicidad.MENSUAL,
        'generacion_anio': hoy.year,
        'generacion_numero': hoy.month,
        'generacion_periodos': PERIODOS_POR_PERIODICIDAD[TipoObligacion.Periodicidad.MENSUAL],
        'estado_filtro': estado_filtro,
        'puede_gestionar': puede_gestionar_clientes(request.user),
        'total_periodo': obligaciones.count(),
        'pendientes_periodo': obligaciones.filter(estado=Obligacion.Estado.PENDIENTE).count(),
        'vencidas_periodo': obligaciones.filter(
            estado__in=(Obligacion.Estado.PENDIENTE, Obligacion.Estado.EN_PROCESO),
            fecha_vencimiento__lt=hoy,
        ).count(),
    })


@login_required
def tipos_obligaciones(request):
    tipos = TipoObligacion.objects.annotate(
        configuraciones_total=Count('configuraciones_clientes', distinct=True),
        obligaciones_total=Count('obligaciones', distinct=True),
    )
    busqueda = request.GET.get('q', '').strip()
    if busqueda:
        tipos = tipos.filter(Q(nombre__icontains=busqueda) | Q(codigo__icontains=busqueda))
    frecuencia = request.GET.get('frecuencia', '')
    frecuencias_validas = {valor for valor, _ in TipoObligacion.Periodicidad.choices}
    if frecuencia not in frecuencias_validas:
        frecuencia = ''
    if frecuencia:
        tipos = tipos.filter(periodicidad=frecuencia)
    estado = request.GET.get('estado', '')
    if estado == 'activos':
        tipos = tipos.filter(activa=True)
    elif estado == 'inactivos':
        tipos = tipos.filter(activa=False)

    query_params = request.GET.copy()
    query_params.pop('pagina', None)
    pagina = Paginator(tipos.order_by('nombre'), 30).get_page(request.GET.get('pagina'))
    return render(request, 'obligaciones/tipos/tipos.html', {
        'titulo_modulo': 'Tipos de obligaciones',
        'descripcion_modulo': 'Administra el catálogo de obligaciones disponibles para asignar a cada cliente.',
        'modulo_activo': 'tipos_obligaciones',
        'tipos': pagina.object_list,
        'page_obj': pagina,
        'query_string': query_params.urlencode(),
        'busqueda': busqueda,
        'frecuencia_filtro': frecuencia,
        'estado_filtro': estado,
        'periodicidades': TipoObligacion.Periodicidad.choices,
        'reglas_vencimiento': TipoObligacion.ReglaVencimiento.choices,
        'puede_gestionar': puede_gestionar_clientes(request.user),
    })


@login_required
def dias_no_laborables(request):
    dias = DiaNoLaborable.objects.all()
    busqueda = request.GET.get('q', '').strip()
    if busqueda:
        dias = dias.filter(descripcion__icontains=busqueda)
    anio = request.GET.get('anio', '')
    if anio.isdigit() and 2000 <= int(anio) <= 2200:
        anio = int(anio)
        dias = dias.filter(fecha__year=anio)
    else:
        anio = ''

    anios_disponibles = {fecha.year for fecha in DiaNoLaborable.objects.dates('fecha', 'year', order='DESC')}
    anios_disponibles.add(timezone.localdate().year)
    if anio:
        anios_disponibles.add(anio)
    query_params = request.GET.copy()
    query_params.pop('pagina', None)
    pagina = Paginator(dias, 30).get_page(request.GET.get('pagina'))
    return render(request, 'obligaciones/feriados/feriados.html', {
        'titulo_modulo': 'Días no laborables',
        'descripcion_modulo': 'Administra los feriados usados para calcular vencimientos.',
        'modulo_activo': 'feriados',
        'dias': pagina.object_list,
        'page_obj': pagina,
        'query_string': query_params.urlencode(),
        'busqueda': busqueda,
        'anio': anio,
        'anios_disponibles': sorted(anios_disponibles, reverse=True),
        'puede_gestionar': puede_gestionar_clientes(request.user),
    })


@solo_gestores_clientes
@require_POST
def configurar_cliente(request):
    cliente_id = request.POST.get('cliente_id', '')
    volver = request.POST.get('volver', '')
    cliente = get_object_or_404(Cliente, pk=cliente_id, estado=Cliente.Estado.ACTIVO)
    tipo_ids = set(request.POST.getlist('tipos'))
    tipos = list(TipoObligacion.objects.filter(pk__in=tipo_ids, activa=True))
    if len(tipos) != len(tipo_ids):
        messages.error(request, 'La selección contiene tipos de obligación no válidos.')
        return _redirigir_cliente(cliente.pk, volver)

    fecha_inicio = parse_date(request.POST.get('fecha_inicio', ''))
    with transaction.atomic():
        ConfiguracionCliente.objects.filter(cliente=cliente).update(activa=False)
        for tipo in tipos:
            configuracion, creada = ConfiguracionCliente.objects.get_or_create(
                cliente=cliente,
                tipo=tipo,
                defaults={'fecha_inicio': fecha_inicio or cliente.fecha_inicio or timezone.localdate(), 'activa': True},
            )
            if not creada:
                configuracion.activa = True
                if fecha_inicio:
                    configuracion.fecha_inicio = fecha_inicio
                configuracion.save(update_fields=('activa', 'fecha_inicio'))
    registrar_historial(
        cliente=cliente,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.OBLIGACION,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=cliente.nombre,
        titulo='Configuración de obligaciones actualizada',
        descripcion=f'{len(tipos)} tipo(s) activo(s) para el cliente.',
    )

    periodicidad = request.POST.get('periodicidad', TipoObligacion.Periodicidad.MENSUAL)
    hoy = timezone.localdate()
    try:
        anio = int(request.POST.get('anio', hoy.year))
        numero = int(request.POST.get(
            'periodo_numero',
            hoy.month if periodicidad == TipoObligacion.Periodicidad.MENSUAL else 0,
        ))
    except (TypeError, ValueError):
        messages.success(request, f'Se guardó la configuración de {cliente.nombre}.')
        messages.warning(request, 'La configuración se guardó, pero no se pudo generar el período seleccionado.')
        return _redirigir_cliente(cliente.pk, volver)

    maximo = len(PERIODOS_POR_PERIODICIDAD.get(periodicidad, ()))
    periodo_valido = (
        periodicidad in {valor for valor, _ in TipoObligacion.Periodicidad.choices}
        and 2000 <= anio <= 2200
        and ((1 <= numero <= maximo) if maximo else numero == 0)
    )
    if not periodo_valido:
        messages.success(request, f'Se guardó la configuración de {cliente.nombre}.')
        messages.warning(request, 'La configuración se guardó, pero el período seleccionado no es válido.')
        return _redirigir_cliente(cliente.pk, volver)

    resultado = generar_obligaciones(periodicidad, anio, numero, cliente_id=cliente.pk, usuario=request.user)
    mensaje = (
        f"Se guardó la configuración de {cliente.nombre}: "
        f"{resultado['creadas']} obligaciones y {resultado['tareas_creadas']} tareas creadas; "
        'los honorarios se generan por separado desde el módulo Honorarios.'
    )
    if resultado['sin_vigencia']:
        mensaje += f" {resultado['sin_vigencia']} se omitieron porque su fecha de inicio es posterior al período."
    if resultado['errores']:
        messages.warning(request, mensaje)
        for error in resultado['errores'][:3]:
            messages.error(request, error)
    else:
        messages.success(request, mensaje)
    return _redirigir_cliente(cliente.pk, volver)



@solo_gestores_clientes
@require_POST
def generar(request):
    periodicidad = request.POST.get('periodicidad', '')
    periodicidades_validas = {valor for valor, _ in TipoObligacion.Periodicidad.choices}
    alcance = request.POST.get('alcance', 'todos')
    cliente = None
    if alcance == 'cliente':
        cliente_id = request.POST.get('cliente_id', '').strip()
        if not cliente_id.isdigit():
            messages.error(request, 'Selecciona un cliente para generar sus obligaciones.')
            return redirect('obligaciones:index')
        cliente = get_object_or_404(
            Cliente,
            pk=int(cliente_id),
            estado=Cliente.Estado.ACTIVO,
        )
    elif alcance != 'todos':
        messages.error(request, 'Selecciona si deseas generar para todos los clientes o para uno.')
        return redirect('obligaciones:index')

    try:
        anio = int(request.POST.get('anio', ''))
        numero = int(request.POST.get('periodo_numero', '0'))
    except (TypeError, ValueError):
        messages.error(request, 'Ingresa un año y período válidos.')
        return redirect('obligaciones:index')

    maximo = len(PERIODOS_POR_PERIODICIDAD.get(periodicidad, ()))
    if periodicidad not in periodicidades_validas or not 2000 <= anio <= 2200 or (maximo and not 1 <= numero <= maximo) or (not maximo and numero != 0):
        messages.error(request, 'Selecciona una periodicidad y un período válidos.')
        return redirect('obligaciones:index')

    resultado = generar_obligaciones(
        periodicidad,
        anio,
        numero,
        cliente_id=cliente.pk if cliente else None,
        usuario=request.user,
    )
    alcance_texto = f'para {cliente.nombre}' if cliente else 'para todos los clientes'
    texto = (
        f"Se generaron {resultado['creadas']} obligaciones y {resultado['tareas_creadas']} tareas "
        f"{alcance_texto}; "
        f"{resultado['existentes']} obligaciones ya existían. Los honorarios se generan por separado."
    )
    if resultado['sin_vigencia']:
        texto += f" {resultado['sin_vigencia']} se omitieron porque su fecha de inicio es posterior al período."
    if resultado['errores']:
        texto += f" No se generaron {len(resultado['errores'])} por falta de datos o configuración."
        messages.warning(request, texto)
        for error in resultado['errores'][:3]:
            messages.error(request, error)
    else:
        messages.success(request, texto)
    return redirect('obligaciones:index')


@solo_gestores_clientes
@require_POST
@transaction.atomic
def eliminar_obligacion(request, obligacion_id):
    obligacion = get_object_or_404(
        Obligacion.objects.select_related('cliente', 'tipo'),
        pk=obligacion_id,
    )
    cliente = obligacion.cliente
    tipo_nombre = obligacion.tipo.nombre
    periodo = obligacion.periodo_etiqueta
    tenia_cobro = obligacion.cobro_id is not None
    obligacion.delete()

    registrar_historial(
        cliente=cliente,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.OBLIGACION,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=tipo_nombre,
        titulo=f'Obligación eliminada: {tipo_nombre}',
        descripcion=f'{periodo} · Se eliminó también la tarea asociada.',
    )
    if tenia_cobro:
        messages.warning(
            request,
            'Se eliminó la obligación y su tarea; el cobro asociado se conservó y quedó desvinculado.',
        )
    else:
        messages.success(request, 'Se eliminó la obligación y su tarea asociada.')
    return _redirigir_obligaciones(request)


@solo_gestores_clientes
@require_POST
def actualizar_estado(request, obligacion_id):
    obligacion = get_object_or_404(Obligacion, pk=obligacion_id)
    estado = request.POST.get('estado', '')
    estados_validos = {valor for valor, _ in Obligacion.Estado.choices}
    if estado not in estados_validos:
        messages.error(request, 'Selecciona un estado válido.')
        return redirect('obligaciones:index')
    comentario = request.POST.get('comentario', '').strip()
    if len(comentario) > MAX_COMENTARIO_ESTADO:
        messages.error(request, 'El comentario no puede superar 2000 caracteres.')
        return redirect('obligaciones:index')
    if estado == obligacion.estado:
        messages.info(request, 'La obligación ya tiene ese estado.')
        return redirect('obligaciones:index')

    obligacion.estado = estado
    if estado == Obligacion.Estado.COMPLETADA:
        obligacion.completada_por = request.user
        obligacion.completada_en = timezone.now()
    else:
        obligacion.completada_por = None
        obligacion.completada_en = None
    obligacion.save(update_fields=('estado', 'completada_por', 'completada_en', 'actualizada_en'))
    registrar_historial(
        cliente=obligacion.cliente,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.OBLIGACION,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=obligacion.tipo.nombre,
        titulo=f'Estado de obligación actualizado: {obligacion.tipo.nombre}',
        descripcion=descripcion_cambio_estado(obligacion.get_estado_display(), comentario),
        obligacion=obligacion,
    )
    messages.success(request, 'Se actualizó el estado de la obligación.')
    return redirect('obligaciones:index')


@solo_gestores_clientes
@require_POST
def actualizar_vencimiento(request, obligacion_id):
    obligacion = get_object_or_404(Obligacion, pk=obligacion_id)
    fecha_vencimiento = parse_date(request.POST.get('fecha_vencimiento', ''))
    if fecha_vencimiento is None:
        messages.error(request, 'Ingresa una fecha de vencimiento válida.')
    else:
        obligacion.fecha_vencimiento = fecha_vencimiento
        obligacion.save(update_fields=('fecha_vencimiento', 'actualizada_en'))
        registrar_historial(
            cliente=obligacion.cliente,
            usuario=request.user,
            tipo_accion=EntradaHistorial.TipoAccion.OBLIGACION,
            seccion=EntradaHistorial.Seccion.OBLIGACIONES,
            referencia=obligacion.tipo.nombre,
            titulo=f'Vencimiento actualizado: {obligacion.tipo.nombre}',
            descripcion=f'{obligacion.periodo_etiqueta} · Nueva fecha: {fecha_vencimiento:%d/%m/%Y}',
        )
        messages.success(request, 'Se guardó la fecha de vencimiento.')
    return redirect('obligaciones:index')


def _guardar_tipo(request, tipo=None):
    es_nuevo = tipo is None
    nombre = request.POST.get('nombre', '').strip()
    periodicidad = request.POST.get('periodicidad', '')
    regla = request.POST.get('regla_vencimiento', TipoObligacion.ReglaVencimiento.MANUAL)
    codigo = request.POST.get('codigo', '').strip() or (tipo.codigo if tipo else slugify(nombre))
    codigo = slugify(codigo)[:40]
    periodicidades_validas = {valor for valor, _ in TipoObligacion.Periodicidad.choices}
    reglas_validas = {valor for valor, _ in TipoObligacion.ReglaVencimiento.choices}

    try:
        dia = int(request.POST.get('dia_vencimiento', '')) if request.POST.get('dia_vencimiento', '').strip() else None
        meses_despues = int(request.POST.get('meses_despues_periodo', '1'))
    except (TypeError, ValueError):
        messages.error(request, 'El día y los meses de desplazamiento deben ser números válidos.')
        return redirect('obligaciones:tipos')

    if not nombre or len(nombre) > 100 or not codigo:
        messages.error(request, 'El nombre del tipo es obligatorio y debe generar un código válido.')
        return redirect('obligaciones:tipos')
    if periodicidad not in periodicidades_validas or regla not in reglas_validas:
        messages.error(request, 'Selecciona una periodicidad y una regla válidas.')
        return redirect('obligaciones:tipos')
    if not 0 <= meses_despues <= 12:
        messages.error(request, 'El desplazamiento debe estar entre 0 y 12 meses.')
        return redirect('obligaciones:tipos')

    tipo = tipo or TipoObligacion()
    tipo.codigo = codigo
    tipo.nombre = nombre
    tipo.periodicidad = periodicidad
    tipo.regla_vencimiento = regla
    tipo.dia_vencimiento = dia if regla == TipoObligacion.ReglaVencimiento.DIA_FIJO else None
    tipo.meses_despues_periodo = meses_despues
    tipo.activa = request.POST.get('activa') == 'on'
    try:
        tipo.full_clean()
    except ValidationError as error:
        messages.error(request, ' '.join(error.messages))
        return redirect('obligaciones:tipos')
    tipo.save()
    registrar_historial(
        cliente=None,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.CREACION if es_nuevo else EntradaHistorial.TipoAccion.MODIFICACION,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=tipo.nombre,
        titulo=f'Tipo de obligación guardado: {tipo.nombre}',
        descripcion=f'Periodicidad: {tipo.get_periodicidad_display()}',
    )
    messages.success(request, f'Se guardó el tipo de obligación {tipo.nombre}.')
    return redirect('obligaciones:tipos')


@solo_gestores_clientes
@require_POST
def crear_tipo(request):
    return _guardar_tipo(request)


@solo_gestores_clientes
@require_POST
def editar_tipo(request, tipo_id):
    tipo = get_object_or_404(TipoObligacion, pk=tipo_id)
    return _guardar_tipo(request, tipo)


@solo_gestores_clientes
@require_POST
def cambiar_estado_tipo(request, tipo_id):
    tipo = get_object_or_404(TipoObligacion, pk=tipo_id)
    tipo.activa = not tipo.activa
    tipo.save(update_fields=('activa',))
    estado = 'activado' if tipo.activa else 'desactivado'
    registrar_historial(
        cliente=None,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.MODIFICACION,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=tipo.nombre,
        titulo=f'Tipo de obligación {estado}: {tipo.nombre}',
    )
    messages.success(request, f'Se {estado} el tipo de obligación {tipo.nombre}.')
    return redirect('obligaciones:tipos')


@solo_gestores_clientes
@require_POST
def eliminar_tipo(request, tipo_id):
    tipo = get_object_or_404(TipoObligacion, pk=tipo_id)
    nombre = tipo.nombre
    if tipo.configuraciones_clientes.exists() or tipo.obligaciones.exists():
        messages.error(request, 'No se puede eliminar este tipo porque está asignado a clientes o tiene obligaciones generadas. Puedes desactivarlo.')
        return redirect('obligaciones:tipos')
    try:
        with transaction.atomic():
            tipo.delete()
    except ProtectedError:
        messages.error(request, 'No se puede eliminar este tipo porque está siendo utilizado. Puedes desactivarlo.')
        return redirect('obligaciones:tipos')
    registrar_historial(
        cliente=None,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.OTRO,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=nombre,
        titulo=f'Tipo de obligación eliminado: {nombre}',
    )
    messages.success(request, f'Se eliminó el tipo de obligación {nombre}.')
    return redirect('obligaciones:tipos')


@solo_gestores_clientes
@require_POST
def crear_dia_no_laborable(request):
    fecha = parse_date(request.POST.get('fecha', ''))
    descripcion = request.POST.get('descripcion', '').strip()
    if fecha is None or not descripcion or len(descripcion) > 120:
        messages.error(request, 'Ingresa una fecha válida y una descripción de hasta 120 caracteres.')
        return redirect('obligaciones:index')
    _, creado = DiaNoLaborable.objects.get_or_create(fecha=fecha, defaults={'descripcion': descripcion})
    if creado:
        registrar_historial(
            cliente=None,
            usuario=request.user,
            tipo_accion=EntradaHistorial.TipoAccion.CREACION,
            seccion=EntradaHistorial.Seccion.OBLIGACIONES,
            referencia=descripcion,
            titulo=f'Día no laborable registrado: {fecha:%d/%m/%Y}',
        )
        messages.success(request, f'Se registró el día no laborable {fecha:%d/%m/%Y}.')
    else:
        messages.warning(request, 'Ya existe un día no laborable con esa fecha.')
    return redirect('obligaciones:feriados')


@solo_gestores_clientes
@require_POST
def editar_dia_no_laborable(request, dia_id):
    dia = get_object_or_404(DiaNoLaborable, pk=dia_id)
    fecha = parse_date(request.POST.get('fecha', ''))
    descripcion = request.POST.get('descripcion', '').strip()
    if fecha is None or not descripcion or len(descripcion) > 120:
        messages.error(request, 'Ingresa una fecha válida y una descripción de hasta 120 caracteres.')
        return redirect('obligaciones:feriados')
    if DiaNoLaborable.objects.filter(fecha=fecha).exclude(pk=dia.pk).exists():
        messages.error(request, 'Ya existe un día no laborable con esa fecha.')
        return redirect('obligaciones:feriados')
    dia.fecha = fecha
    dia.descripcion = descripcion
    dia.save(update_fields=('fecha', 'descripcion'))
    registrar_historial(
        cliente=None,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.MODIFICACION,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=descripcion,
        titulo=f'Día no laborable actualizado: {fecha:%d/%m/%Y}',
    )
    messages.success(request, f'Se actualizó el día no laborable {fecha:%d/%m/%Y}.')
    return redirect('obligaciones:feriados')


@solo_gestores_clientes
@require_POST
def eliminar_dia_no_laborable(request, dia_id):
    dia = get_object_or_404(DiaNoLaborable, pk=dia_id)
    registrar_historial(
        cliente=None,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.OTRO,
        seccion=EntradaHistorial.Seccion.OBLIGACIONES,
        referencia=dia.descripcion,
        titulo=f'Día no laborable eliminado: {dia.fecha:%d/%m/%Y}',
    )
    dia.delete()
    messages.success(request, 'Se eliminó el día no laborable.')
    return redirect('obligaciones:feriados')
