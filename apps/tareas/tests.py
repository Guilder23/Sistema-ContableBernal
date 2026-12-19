from datetime import date
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.clientes.models import Cliente
from apps.historial.models import EntradaHistorial
from apps.obligaciones.models import ConfiguracionCliente, Obligacion, TipoObligacion
from apps.obligaciones.services import generar_obligaciones
from apps.usuarios.models import PerfilUsuario

from .models import Tarea


class TareasIntegracionTests(TestCase):
	def setUp(self):
		user_model = get_user_model()
		self.admin = user_model.objects.create_superuser(username='admin_tareas', password='AdminTareas123!')
		self.auxiliar = user_model.objects.create_user(username='auxiliar_1', password='Auxiliar123!')
		PerfilUsuario.objects.update_or_create(
			usuario=self.auxiliar,
			defaults={'rol': PerfilUsuario.Rol.AUXILIAR},
		)
		self.cliente = Cliente.objects.create(
			nombre='Empresa tareas',
			nit='987654-3',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		self.tipo = TipoObligacion.objects.get(codigo='rcv')
		self.obligacion = self.crear_obligacion('Empresa tareas')
		self.tarea = Tarea.objects.create(obligacion=self.obligacion)

	def crear_obligacion(self, nombre, tipo=None, cliente=None, mes=9, anio=2026):
		cliente = cliente or self.cliente
		tipo = tipo or self.tipo
		return Obligacion.objects.create(
			cliente=cliente,
			tipo=tipo,
			anio=anio,
			periodo_numero=mes if tipo.periodicidad == TipoObligacion.Periodicidad.MENSUAL else 0,
			periodo_inicio=date(anio, mes, 1),
			periodo_fin=date(anio, mes, 30),
			fecha_vencimiento=date(2026, 10, 9),
		)

	def test_generar_obligacion_crea_tarea_una_sola_vez(self):
		otro_cliente = Cliente.objects.create(
			nombre='Cliente automático', nit='111222-1', actividad=Cliente.Actividad.COMERCIAL,
		)
		ConfiguracionCliente.objects.create(cliente=otro_cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		primera = generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 9)
		segunda = generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 9)
		obligacion = Obligacion.objects.get(cliente=otro_cliente, tipo=self.tipo, anio=2026, periodo_numero=9)
		self.assertTrue(Tarea.objects.filter(obligacion=obligacion).exists())
		self.assertEqual(primera['tareas_creadas'], 1)
		self.assertEqual(segunda['tareas_creadas'], 0)

	def test_solo_gestores_pueden_acceder_y_actualizar_tareas(self):
		self.tarea.responsable = self.auxiliar
		self.tarea.save(update_fields=('responsable',))
		self.client.force_login(self.auxiliar)
		respuesta = self.client.get(reverse('tareas:index'))
		self.assertEqual(respuesta.status_code, 403)
		respuesta = self.client.get(reverse('dashboard:index'))
		self.assertEqual(respuesta.status_code, 200)
		self.assertNotContains(respuesta, 'title="Tareas"')
		respuesta = self.client.get(reverse('clientes:detalle', args=(self.cliente.pk,)))
		self.assertEqual(respuesta.status_code, 200)
		self.assertNotContains(respuesta, 'data-tab="tab-tareas"')
		respuesta = self.client.post(reverse('tareas:actualizar_estado', args=(self.tarea.pk,)), {
			'estado': Obligacion.Estado.COMPLETADA,
		})
		self.assertEqual(respuesta.status_code, 403)
		respuesta = self.client.post(reverse('obligaciones:actualizar_estado', args=(self.obligacion.pk,)), {
			'estado': Obligacion.Estado.COMPLETADA,
		})
		self.assertEqual(respuesta.status_code, 403)
		respuesta = self.client.get(reverse('tareas:historial_estados', args=(self.tarea.pk,)))
		self.assertEqual(respuesta.status_code, 403)

	def test_ruta_de_asignacion_ya_no_esta_disponible(self):
		self.client.force_login(self.admin)
		respuesta = self.client.post(f'/tareas/{self.tarea.pk}/asignar/')
		self.assertEqual(respuesta.status_code, 404)

	def test_evidencia_se_valida_y_descarga_con_acceso(self):
		media = TemporaryDirectory()
		self.addCleanup(media.cleanup)
		ajustes = override_settings(MEDIA_ROOT=media.name)
		ajustes.enable()
		self.addCleanup(ajustes.disable)
		self.client.force_login(self.admin)
		respuesta = self.client.post(reverse('tareas:subir_evidencia', args=(self.tarea.pk,)), {
			'evidencia': SimpleUploadedFile('respaldo.pdf', b'%PDF evidencia', content_type='application/pdf'),
		})
		self.assertEqual(respuesta.status_code, 302)
		self.tarea.refresh_from_db()
		self.assertEqual(self.tarea.evidencia_subida_por, self.admin)
		respuesta = self.client.get(reverse('tareas:descargar_evidencia', args=(self.tarea.pk,)))
		self.assertEqual(respuesta.status_code, 200)
		self.assertIn(b'%PDF evidencia', b''.join(respuesta.streaming_content))
		self.assertTrue(EntradaHistorial.objects.filter(
			obligacion=self.obligacion,
			tipo_accion=EntradaHistorial.TipoAccion.DOCUMENTO,
			titulo__startswith='Evidencia agregada a tarea:',
		).exists())

		respuesta = self.client.post(reverse('tareas:eliminar_evidencia', args=(self.tarea.pk,)))
		self.assertEqual(respuesta.status_code, 302)
		self.assertTrue(EntradaHistorial.objects.filter(
			obligacion=self.obligacion,
			tipo_accion=EntradaHistorial.TipoAccion.DOCUMENTO,
			titulo__startswith='Evidencia eliminada de tarea:',
		).exists())

	def test_pantalla_filtra_por_estado_y_muestra_tarea(self):
		self.client.force_login(self.admin)
		respuesta = self.client.get(reverse('tareas:index'), {'estado': Obligacion.Estado.PENDIENTE})
		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'RCV - Septiembre 2026')
		self.assertContains(respuesta, 'data-open-task-modal')
		self.assertNotContains(respuesta, 'data-task-assignment-form')
		self.assertNotContains(respuesta, 'Guardar asignación')

	def test_pantalla_filtra_por_tipo_anio_frecuencia_y_periodo(self):
		tipo_anual = TipoObligacion.objects.create(
			codigo='anual-tareas',
			nombre='Declaración anual de tareas',
			periodicidad=TipoObligacion.Periodicidad.ANUAL,
		)
		obligacion_anual = self.crear_obligacion(
			'Empresa tareas', tipo=tipo_anual, mes=1, anio=2025,
		)
		tarea_anual = Tarea.objects.create(obligacion=obligacion_anual)
		self.client.force_login(self.admin)

		respuesta = self.client.get(reverse('tareas:index'), {
			'tipo': self.tipo.pk,
			'anio': '2026',
			'frecuencia': TipoObligacion.Periodicidad.MENSUAL,
			'periodo_numero': '9',
		})
		self.assertEqual(respuesta.status_code, 200)
		self.assertEqual(list(respuesta.context['tareas']), [self.tarea])
		self.assertEqual(respuesta.context['anios_disponibles'], [2026, 2025])
		self.assertIn((9, 'Septiembre'), respuesta.context['periodo_options'])

		respuesta = self.client.get(reverse('tareas:index'), {
			'tipo': tipo_anual.pk,
			'anio': '2025',
			'frecuencia': TipoObligacion.Periodicidad.ANUAL,
			'periodo_numero': '0',
		})
		self.assertEqual(list(respuesta.context['tareas']), [tarea_anual])
		self.assertIn((0, 'Ejercicio fiscal'), respuesta.context['periodo_options'])

	def test_pantalla_ordena_tareas_por_ultimo_digito_del_nit(self):
		tareas_por_digito = {}
		for digito in (2, 0, 1):
			cliente = Cliente.objects.create(
				nombre=f'Cliente NIT {digito}',
				nit=f'123456-{digito}',
				actividad=Cliente.Actividad.COMERCIAL,
			)
			obligacion = self.crear_obligacion(cliente.nombre, cliente=cliente)
			tareas_por_digito[digito] = Tarea.objects.create(obligacion=obligacion)

		self.client.force_login(self.admin)
		respuesta = self.client.get(reverse('tareas:index'))

		self.assertEqual(respuesta.status_code, 200)
		self.assertEqual(
			list(respuesta.context['tareas']),
			[tareas_por_digito[0], tareas_por_digito[1], tareas_por_digito[2], self.tarea],
		)

	def test_modal_muestra_estado_e_historial_sin_asignacion(self):
		self.client.force_login(self.admin)
		respuesta = self.client.get(reverse('tareas:index'))
		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'Historial de cambios de estado')
		self.assertContains(respuesta, 'data-history-url=')
		self.assertNotContains(respuesta, 'data-task-assignment-form')

	def test_historial_muestra_cambios_de_estado_de_la_obligacion(self):
		self.client.force_login(self.admin)
		self.client.post(reverse('tareas:actualizar_estado', args=(self.tarea.pk,)), {
			'estado': Obligacion.Estado.EN_PROCESO,
			'comentario': 'Falta validar documentos',
		})
		self.client.post(reverse('obligaciones:actualizar_estado', args=(self.obligacion.pk,)), {
			'estado': Obligacion.Estado.COMPLETADA,
			'comentario': 'Documentación recibida\nValidación finalizada',
		})
		self.client.post(reverse('obligaciones:actualizar_estado', args=(self.obligacion.pk,)), {
			'estado': Obligacion.Estado.COMPLETADA,
		})

		respuesta = self.client.get(reverse('tareas:historial_estados', args=(self.tarea.pk,)))

		self.assertEqual(respuesta.status_code, 200)
		entradas = respuesta.json()['entradas']
		self.assertEqual(len(entradas), 2)
		self.assertEqual(entradas[0]['estado'], 'Completada')
		self.assertEqual(entradas[0]['estado_clave'], Obligacion.Estado.COMPLETADA)
		self.assertEqual(entradas[0]['comentario'], 'Documentación recibida\nValidación finalizada')
		self.assertEqual(entradas[0]['usuario'], self.admin.get_full_name() or self.admin.username)
		self.assertEqual(entradas[1]['estado'], 'En proceso')
		self.assertEqual(entradas[1]['comentario'], 'Falta validar documentos')
		self.assertEqual(EntradaHistorial.objects.filter(obligacion=self.obligacion).count(), 2)

	def test_historial_incluye_cambios_previos_sin_vinculo_directo(self):
		EntradaHistorial.objects.create(
			cliente=self.cliente,
			usuario=self.admin,
			tipo_accion=EntradaHistorial.TipoAccion.TAREA,
			seccion=EntradaHistorial.Seccion.TAREAS,
			referencia=self.tarea.titulo,
			titulo=f'Estado de tarea actualizado: {self.tarea.titulo}',
			descripcion='Estado: En proceso',
		)
		self.client.force_login(self.admin)

		respuesta = self.client.get(reverse('tareas:historial_estados', args=(self.tarea.pk,)))

		self.assertEqual(respuesta.status_code, 200)
		self.assertEqual(len(respuesta.json()['entradas']), 1)
		self.assertEqual(respuesta.json()['entradas'][0]['estado'], 'En proceso')
		self.assertEqual(respuesta.json()['entradas'][0]['comentario'], '')

	def test_comentario_de_estado_no_supera_el_limite_del_campo(self):
		self.client.force_login(self.admin)
		self.client.post(reverse('tareas:actualizar_estado', args=(self.tarea.pk,)), {
			'estado': Obligacion.Estado.EN_PROCESO,
			'comentario': 'x' * 2001,
		})

		self.obligacion.refresh_from_db()
		self.assertEqual(self.obligacion.estado, Obligacion.Estado.PENDIENTE)
		self.assertFalse(EntradaHistorial.objects.filter(obligacion=self.obligacion).exists())
