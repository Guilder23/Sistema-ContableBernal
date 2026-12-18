import mimetypes
from urllib.parse import urlencode

from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Case, IntegerField, Q, Value, When
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.clientes.permissions import solo_gestores_clientes
from apps.historial.models import EntradaHistorial
from apps.historial.services import (
    MAX_COMENTARIO_ESTADO,
    descripcion_cambio_estado,
    registrar_historial,
)
from apps.notificaciones.models import Notificacion
from apps.obligaciones.models import (
    PERIODOS_POR_PERIODICIDAD,
    Obligacion,
    TipoObligacion,
)
from apps.usuarios.models import PerfilUsuario

from .models import Tarea


def _tareas_visibles():
    return Tarea.objects.select_related(
        'obligacion__cliente', 'obligacion__tipo', 'obligacion__completada_por',
        'evidencia_subida_por',
    )


def _volver(request):
    destino = request.POST.get('volver', '')
    if url_has_allowed_host_and_scheme(
        destino,
        allowed_hosts={request.get_host()},
        require_https=request.is_secure(),
    ):
        return redirect(destino)
    return redirect('tareas:index')


@solo_gestores_clientes
def index(request):
    tareas_base = _tareas_visibles().annotate(
        nit_ultimo_digito=Case(
            *(
                When(obligacion__cliente__nit__regex=rf'{digito}[^0-9]*$', then=Value(digito))
                for digito in range(10)
            ),
            default=Value(10),
            output_field=IntegerField(),
        )
    )
    tareas = tareas_base
    busqueda = request.GET.get('q', '').strip()
    estado = request.GET.get('estado', '')
    prioridad = request.GET.get('prioridad', '')
    frecuencia = request.GET.get('frecuencia', request.GET.get('periodicidad', ''))

    periodicidades_validas = {valor for valor, _ in TipoObligacion.Periodicidad.choices}
    if frecuencia not in periodicidades_validas:
        frecuencia = ''

    anio = ''
    try:
        if request.GET.get('anio', '').strip():
            anio = int(request.GET['anio'])
        if anio and not 2000 <= anio <= 2200:
            raise ValueError
    except (TypeError, ValueError):
        anio = ''

    periodo_numero = ''
    try:
        periodo_raw = request.GET.get('periodo_numero', '').strip()
        if periodo_raw:
            periodo_numero = int(periodo_raw)
    except (TypeError, ValueError):
        periodo_numero = ''
    periodos_validos = PERIODOS_POR_PERIODICIDAD.get(frecuencia, ())
    maximo_periodos = len(periodos_validos)
    if frecuencia == TipoObligacion.Periodicidad.ANUAL:
        if periodo_numero != '' and periodo_numero != 0:
            periodo_numero = ''
    elif maximo_periodos:
        if periodo_numero != '' and not 1 <= periodo_numero <= maximo_periodos:
            periodo_numero = ''
    else:
        periodo_numero = ''

    if busqueda:
        tareas = tareas.filter(
            Q(obligacion__cliente__nombre__icontains=busqueda)
            | Q(obligacion__tipo__nombre__icontains=busqueda)
            | Q(obligacion__cliente__nit__icontains=busqueda)
        )
    if estado in {valor for valor, _ in Obligacion.Estado.choices}:
        tareas = tareas.filter(obligacion__estado=estado)
    if prioridad in {valor for valor, _ in Tarea.Prioridad.choices}:
        tareas = tareas.filter(prioridad=prioridad)
    if frecuencia in {valor for valor, _ in TipoObligacion.Periodicidad.choices}:
        tareas = tareas.filter(obligacion__tipo__periodicidad=frecuencia)
    tipo_filtro = request.GET.get('tipo', '')
    if tipo_filtro.isdigit():
        tareas = tareas.filter(obligacion__tipo_id=int(tipo_filtro))
    if anio:
        tareas = tareas.filter(obligacion__anio=anio)
    if periodo_numero != '':
        tareas = tareas.filter(obligacion__periodo_numero=periodo_numero)
    tareas = tareas.order_by(
        'nit_ultimo_digito',
        'obligacion__fecha_vencimiento',
        'obligacion__cliente__nombre',
        'obligacion__tipo__nombre',
    )

    query_params = request.GET.copy()
    query_params.pop('pagina', None)
    pagina = Paginator(tareas, 30).get_page(request.GET.get('pagina'))
    hoy = timezone.localdate()
    anios_disponibles = set(tareas_base.values_list('obligacion__anio', flat=True))
    if anio:
        anios_disponibles.add(anio)
    periodo_options = (('', 'Todos'),)
    if frecuencia == TipoObligacion.Periodicidad.ANUAL:
        periodo_options += ((0, 'Ejercicio fiscal'),)
    elif frecuencia in PERIODOS_POR_PERIODICIDAD:
        periodo_options += PERIODOS_POR_PERIODICIDAD[frecuencia]

    return render(request, 'tareas/tareas.html', {
        'tareas': pagina.object_list,
        'page_obj': pagina,
        'query_string': query_params.urlencode(),
        'busqueda': busqueda,
        'estado_filtro': estado,
        'prioridad_filtro': prioridad,
        'frecuencia_filtro': frecuencia,
        'tipo_filtro': tipo_filtro,
        'anio': anio,
        'periodo_numero': periodo_numero,
        'estados': Obligacion.Estado.choices,
        'prioridades': Tarea.Prioridad.choices,
        'frecuencias': TipoObligacion.Periodicidad.choices,
        'tipos_filtro': TipoObligacion.objects.filter(
            Q(activa=True) | Q(obligaciones__tarea__isnull=False)
        ).distinct().order_by('nombre'),
        'anios_disponibles': sorted(anios_disponibles, reverse=True),
        'periodo_options': periodo_options,
        'total_tareas': tareas.count(),
        'pendientes': tareas.filter(obligacion__estado=Obligacion.Estado.PENDIENTE).count(),
        'vencidas': tareas.filter(
            obligacion__estado__in=(Obligacion.Estado.PENDIENTE, Obligacion.Estado.EN_PROCESO),
            obligacion__fecha_vencimiento__lt=hoy,
        ).count(),
        'hoy': hoy,
        'volver': request.get_full_path(),
    })


@solo_gestores_clientes
@require_POST
@transaction.atomic
def actualizar_estado(request, tarea_id):
    tarea = get_object_or_404(_tareas_visibles(), pk=tarea_id)
    estado = request.POST.get('estado', '')
    estados_validos = {valor for valor, _ in Obligacion.Estado.choices}
    if estado not in estados_validos:
        messages.error(request, 'Selecciona un estado válido.')
        return _volver(request)
    comentario = request.POST.get('comentario', '').strip()
    if len(comentario) > MAX_COMENTARIO_ESTADO:
        messages.error(request, 'El comentario no puede superar 2000 caracteres.')
        return _volver(request)

    obligacion = tarea.obligacion
    estado_anterior = obligacion.estado
    if estado == estado_anterior:
        messages.info(request, 'La tarea ya tiene ese estado.')
        return _volver(request)
    obligacion.estado = estado
    if estado == Obligacion.Estado.COMPLETADA:
        obligacion.completada_por = request.user
        obligacion.completada_en = timezone.now()
    else:
        obligacion.completada_por = None
        obligacion.completada_en = None
    obligacion.save(update_fields=('estado', 'completada_por', 'completada_en', 'actualizada_en'))
    registrar_historial(
        cliente=tarea.cliente,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.TAREA,
        seccion=EntradaHistorial.Seccion.TAREAS,
        referencia=tarea.titulo,
        titulo=f'Estado de tarea actualizado: {tarea.titulo}',
        descripcion=descripcion_cambio_estado(obligacion.get_estado_display(), comentario),
        obligacion=obligacion,
    )
    if estado == Obligacion.Estado.COMPLETADA and estado_anterior != Obligacion.Estado.COMPLETADA:
        responsables = get_user_model().objects.filter(is_active=True).filter(
            Q(is_superuser=True)
            | Q(perfil__rol__in=(PerfilUsuario.Rol.ADMINISTRADOR, PerfilUsuario.Rol.SECRETARIO))
        ).exclude(pk=request.user.pk).distinct()
        url = f"{reverse('tareas:index')}?{urlencode({'q': tarea.cliente.nombre})}"
        Notificacion.objects.bulk_create([
            Notificacion(
                destinatario=destinatario,
                actor=request.user,
                tipo=Notificacion.Tipo.TAREA_COMPLETADA,
                titulo='Tarea completada',
                mensaje=f'{tarea.titulo} · {tarea.cliente.nombre}',
                url=url,
            )
            for destinatario in responsables
        ])
    messages.success(request, f'Se actualizó el estado de {tarea.titulo}.')
    return _volver(request)


@solo_gestores_clientes
def historial_estados(request, tarea_id):
    tarea = get_object_or_404(_tareas_visibles(), pk=tarea_id)
    historial_legacy = (
        Q(obligacion__isnull=True)
        & Q(cliente_id=tarea.obligacion.cliente_id)
        & (
            Q(
                tipo_accion=EntradaHistorial.TipoAccion.TAREA,
                seccion=EntradaHistorial.Seccion.TAREAS,
                referencia=tarea.titulo,
                titulo__startswith='Estado de tarea actualizado:',
            )
            | Q(
                tipo_accion=EntradaHistorial.TipoAccion.OBLIGACION,
                seccion=EntradaHistorial.Seccion.OBLIGACIONES,
                referencia=tarea.obligacion.tipo.nombre,
                descripcion__startswith=f'{tarea.obligacion.periodo_etiqueta} · ',
            )
        )
    )
    entradas = EntradaHistorial.objects.filter(
        Q(obligacion=tarea.obligacion) | historial_legacy,
    ).select_related('usuario').order_by('-creado_en')
    estados_por_etiqueta = {etiqueta: valor for valor, etiqueta in Obligacion.Estado.choices}

    def serializar_entrada(entrada):
        lineas = entrada.descripcion.splitlines()
        primera_linea = lineas[0].strip() if lineas else ''
        if primera_linea.startswith('Estado:'):
            estado = primera_linea.partition(':')[2].strip()
        elif ' · ' in primera_linea:
            estado = primera_linea.rsplit(' · ', 1)[1].strip()
        else:
            estado = primera_linea
        comentario = ''
        for indice, linea in enumerate(lineas[1:], start=1):
            if linea.startswith('Comentario:'):
                comentario = '\n'.join(
                    [linea.partition(':')[2].lstrip(), *lineas[indice + 1:]]
                ).strip()
                break
        return {
            'estado': estado,
            'estado_clave': estados_por_etiqueta.get(estado, ''),
            'comentario': comentario,
            'usuario': (
                entrada.usuario.get_full_name() or entrada.usuario.username
                if entrada.usuario else 'Usuario no disponible'
            ),
            'fecha': timezone.localtime(entrada.creado_en).strftime('%d/%m/%Y %H:%M'),
        }

    return JsonResponse({
        'entradas': [serializar_entrada(entrada) for entrada in entradas],
    })


@solo_gestores_clientes
@require_POST
def subir_evidencia(request, tarea_id):
    tarea = get_object_or_404(_tareas_visibles(), pk=tarea_id)
    archivo = request.FILES.get('evidencia')
    if not archivo:
        messages.error(request, 'Selecciona un archivo de evidencia.')
        return _volver(request)

    archivo_anterior = tarea.evidencia.name if tarea.evidencia else ''
    usuario_anterior = tarea.evidencia_subida_por
    tarea.evidencia = archivo
    tarea.evidencia_subida_por = request.user
    try:
        tarea.full_clean()
    except ValidationError as error:
        tarea.evidencia = archivo_anterior
        tarea.evidencia_subida_por = usuario_anterior
        messages.error(request, ' '.join(error.messages))
        return _volver(request)

    tarea.save(update_fields=('evidencia', 'evidencia_subida_por', 'actualizada_en'))
    registrar_historial(
        cliente=tarea.cliente,
        usuario=request.user,
        tipo_accion=EntradaHistorial.TipoAccion.DOCUMENTO,
        seccion=EntradaHistorial.Seccion.DOCUMENTOS,
        referencia=tarea.titulo,
        titulo=f'Evidencia agregada a tarea: {tarea.titulo}',
        descripcion=tarea.evidencia_nombre,
        obligacion=tarea.obligacion,
    )
    if archivo_anterior and archivo_anterior != tarea.evidencia.name:
        tarea.evidencia.storage.delete(archivo_anterior)
    messages.success(request, 'Se guardó la evidencia de la tarea.')
    return _volver(request)


@solo_gestores_clientes
def descargar_evidencia(request, tarea_id):
    tarea = get_object_or_404(_tareas_visibles(), pk=tarea_id)
    if not tarea.evidencia:
        messages.error(request, 'Esta tarea todavía no tiene evidencia.')
        return redirect('tareas:index')
    archivo = tarea.evidencia.open('rb')
    content_type, _ = mimetypes.guess_type(tarea.evidencia.name)
    return FileResponse(
        archivo,
        as_attachment=True,
        filename=tarea.evidencia_nombre,
        content_type=content_type or 'application/octet-stream',
    )


@solo_gestores_clientes
@require_POST
def eliminar_evidencia(request, tarea_id):
    tarea = get_object_or_404(_tareas_visibles(), pk=tarea_id)
    if tarea.evidencia:
        nombre_evidencia = tarea.evidencia_nombre
        tarea.evidencia.delete(save=False)
        tarea.evidencia_subida_por = None
        tarea.save(update_fields=('evidencia', 'evidencia_subida_por', 'actualizada_en'))
        registrar_historial(
            cliente=tarea.cliente,
            usuario=request.user,
            tipo_accion=EntradaHistorial.TipoAccion.DOCUMENTO,
            seccion=EntradaHistorial.Seccion.DOCUMENTOS,
            referencia=tarea.titulo,
            titulo=f'Evidencia eliminada de tarea: {tarea.titulo}',
            descripcion=nombre_evidencia,
            obligacion=tarea.obligacion,
        )
        messages.success(request, 'Se eliminó la evidencia de la tarea.')
    return _volver(request)
