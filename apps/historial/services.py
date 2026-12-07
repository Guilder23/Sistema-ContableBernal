from apps.historial.models import EntradaHistorial


MAX_COMENTARIO_ESTADO = 2000


def descripcion_cambio_estado(estado, comentario=''):
	descripcion = f'Estado: {estado}'
	if comentario:
		descripcion += f'\nComentario: {comentario}'
	return descripcion


def registrar_historial(
	cliente,
	usuario,
	tipo_accion,
	titulo,
	descripcion='',
	seccion=EntradaHistorial.Seccion.OTRO,
	referencia='',
	obligacion=None,
):
	try:
		return EntradaHistorial.objects.create(
			cliente=cliente,
			obligacion=obligacion,
			usuario=usuario if getattr(usuario, 'is_authenticated', False) else None,
			tipo_accion=tipo_accion,
			seccion=seccion,
			referencia=(referencia or getattr(cliente, 'nombre', ''))[:180],
			titulo=titulo,
			descripcion=descripcion,
		)
	except Exception:
		return None
