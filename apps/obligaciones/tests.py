from datetime import date

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse

from apps.clientes.models import Cliente
from apps.historial.models import EntradaHistorial
from apps.honorarios.models import CobroHonorario, TarifaCliente
from apps.tareas.models import Tarea

from .models import ConfiguracionCliente, DiaNoLaborable, Obligacion, TipoObligacion
from .services import calcular_vencimiento, generar_obligaciones, periodo_de_obligacion


class VencimientosTests(TestCase):
	def setUp(self):
		self.cliente = Cliente.objects.create(
			nombre='Empresa de prueba',
			nit='102030405-6',
			actividad=Cliente.Actividad.COMERCIAL,
		)

	def crear_tipo(self, codigo, regla, periodicidad=TipoObligacion.Periodicidad.MENSUAL, dia=None):
		return TipoObligacion.objects.create(
			codigo=codigo,
			nombre=codigo.upper(),
			periodicidad=periodicidad,
			regla_vencimiento=regla,
			dia_vencimiento=dia,
		)

	def test_dia_fijo_mueve_vencimiento_al_siguiente_habil(self):
		tipo = self.crear_tipo('rcv_test', TipoObligacion.ReglaVencimiento.DIA_FIJO, dia=9)
		DiaNoLaborable.objects.create(fecha=date(2026, 9, 9), descripcion='Feriado de prueba')
		self.assertEqual(
			calcular_vencimiento(tipo, self.cliente, date(2026, 8, 31), {date(2026, 9, 9)}),
			date(2026, 9, 10),
		)

	def test_nit_define_dia_y_ajusta_fin_de_semana(self):
		tipo = self.crear_tipo('iva_test', TipoObligacion.ReglaVencimiento.DIGITO_NIT)
		self.assertEqual(calcular_vencimiento(tipo, self.cliente, date(2026, 8, 31)), date(2026, 9, 21))

	def test_ultimo_habil_considera_feriados_configurados(self):
		tipo = self.crear_tipo('gestora_test', TipoObligacion.ReglaVencimiento.ULTIMO_HABIL)
		DiaNoLaborable.objects.create(fecha=date(2026, 9, 30), descripcion='Feriado de prueba')
		self.assertEqual(
			calcular_vencimiento(tipo, self.cliente, date(2026, 8, 31), {date(2026, 9, 30)}),
			date(2026, 9, 29),
		)

	def test_cierre_fiscal_usa_actividad_del_cliente(self):
		self.cliente.actividad = Cliente.Actividad.INDUSTRIAL
		tipo = self.crear_tipo(
			'iue_test',
			TipoObligacion.ReglaVencimiento.CIERRE_FISCAL_120,
			TipoObligacion.Periodicidad.ANUAL,
		)
		periodo_inicio, periodo_fin = periodo_de_obligacion(tipo, self.cliente, 2026, 0)
		self.assertEqual(periodo_inicio, date(2025, 4, 1))
		self.assertEqual(periodo_fin, date(2026, 3, 31))
		self.assertEqual(calcular_vencimiento(tipo, self.cliente, periodo_fin), date(2026, 7, 29))

	def test_bimensual_vence_ultimo_habil_de_marzo(self):
		tipo = self.crear_tipo(
			'hotel_test',
			TipoObligacion.ReglaVencimiento.ULTIMO_HABIL,
			TipoObligacion.Periodicidad.BIMENSUAL,
		)
		periodo_inicio, periodo_fin = periodo_de_obligacion(tipo, self.cliente, 2026, 1)
		self.assertEqual((periodo_inicio, periodo_fin), (date(2026, 1, 1), date(2026, 2, 28)))
		self.assertEqual(calcular_vencimiento(tipo, self.cliente, periodo_fin), date(2026, 3, 31))

	def test_semestral_vence_en_julio_y_enero(self):
		tipo = self.crear_tipo(
			'construccion_test',
			TipoObligacion.ReglaVencimiento.ULTIMO_HABIL,
			TipoObligacion.Periodicidad.SEMESTRAL,
		)
		inicio_primer_semestre, fin_primer_semestre = periodo_de_obligacion(tipo, self.cliente, 2026, 1)
		inicio_segundo_semestre, fin_segundo_semestre = periodo_de_obligacion(tipo, self.cliente, 2026, 2)
		self.assertEqual((inicio_primer_semestre, fin_primer_semestre), (date(2026, 1, 1), date(2026, 6, 30)))
		self.assertEqual((inicio_segundo_semestre, fin_segundo_semestre), (date(2026, 7, 1), date(2026, 12, 31)))
		self.assertEqual(calcular_vencimiento(tipo, self.cliente, fin_primer_semestre), date(2026, 7, 31))
		self.assertEqual(calcular_vencimiento(tipo, self.cliente, fin_segundo_semestre), date(2027, 1, 29))


class ObligacionesIntegracionTests(TestCase):
	def setUp(self):
		self.usuario = get_user_model().objects.create_superuser(username='admin', password='ClaveSegura123!')
		self.cliente = Cliente.objects.create(
			nombre='Cliente integrado',
			nit='123456-1',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		self.tipo = TipoObligacion.objects.get(codigo='rcv')

	def test_generacion_es_idempotente(self):
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		primera = generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 8)
		segunda = generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 8)
		self.assertEqual(primera['creadas'], 1)
		self.assertEqual(segunda['creadas'], 0)
		self.assertEqual(segunda['existentes'], 1)
		self.assertEqual(Obligacion.objects.count(), 1)

	def test_cobro_extraordinario_no_interfiere_con_cobro_de_obligaciones(self):
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		TarifaCliente.objects.create(cliente=self.cliente, monto_mensual_sin_movimiento='100.00')
		extraordinario = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
			tipo_ingreso=CobroHonorario.TipoIngreso.EXTRAORDINARIO,
			anio=2026,
			periodo_numero=8,
			concepto='Trámite puntual',
			monto_total='50.00',
		)

		generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 8)

		obligacion = Obligacion.objects.get(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=8,
		)
		self.assertFalse(CobroHonorario.objects.filter(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
			anio=2026,
			periodo_numero=8,
		).exists())
		self.assertIsNone(obligacion.cobro_id)
		self.assertEqual(extraordinario.periodo_tipo, CobroHonorario.Periodicidad.EXTRA)

	def test_obligacion_se_asocia_a_un_cobro_recurrente_existente(self):
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		cobro = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
			anio=2026,
			periodo_numero=8,
			concepto='Honorario agosto',
			monto_total='100.00',
		)

		generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 8)

		obligacion = Obligacion.objects.get(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=8,
		)
		self.assertEqual(obligacion.cobro_id, cobro.pk)
		self.assertEqual(CobroHonorario.objects.filter(cliente=self.cliente).count(), 1)

	def test_cobros_recurrentes_unicos_y_extras_multiples_por_periodo(self):
		datos_periodo = {
			'cliente': self.cliente,
			'anio': 2026,
			'periodo_numero': 11,
			'concepto': 'Honorario de noviembre',
			'monto_total': '100.00',
		}
		CobroHonorario.objects.create(
			**datos_periodo,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
		)
		with self.assertRaises(IntegrityError):
			with transaction.atomic():
				CobroHonorario.objects.create(
					**datos_periodo,
					periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
				)

		for concepto in ('Trámite 1', 'Trámite 2'):
			CobroHonorario.objects.create(
				**{**datos_periodo, 'concepto': concepto},
				periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
				tipo_ingreso=CobroHonorario.TipoIngreso.EXTRAORDINARIO,
			)
		self.assertEqual(
			CobroHonorario.objects.filter(
				cliente=self.cliente,
				periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
				anio=2026,
				periodo_numero=11,
			).count(),
			2,
		)

	def test_generar_obligaciones_no_genera_honorarios_automaticamente(self):
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		TarifaCliente.objects.create(
			cliente=self.cliente,
			monto_mensual_sin_movimiento='300.00',
		)
		resultado = generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 8)
		segunda = generar_obligaciones(TipoObligacion.Periodicidad.MENSUAL, 2026, 8)
		cobros = CobroHonorario.objects.filter(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
			anio=2026,
			periodo_numero=8,
		)
		self.assertEqual(cobros.count(), 0)
		self.assertEqual(resultado['creadas'], 1)
		self.assertEqual(resultado['tareas_creadas'], 1)
		self.assertEqual(segunda['creadas'], 0)
		self.assertEqual(segunda['tareas_creadas'], 0)
		obligacion = Obligacion.objects.get(cliente=self.cliente, tipo=self.tipo, anio=2026, periodo_numero=8)
		self.assertIsNone(obligacion.cobro_id)
		self.assertTrue(Tarea.objects.filter(obligacion=obligacion).exists())
		self.client.force_login(self.usuario)
		honorarios = self.client.get(f"{reverse('honorarios:index')}?anio=2026")
		ingresos = self.client.get(f"{reverse('ingresos:index')}?anio=2026")
		self.assertNotContains(honorarios, 'RCV')
		self.assertNotContains(ingresos, 'RCV')

	def test_obligaciones_bimensuales_y_semestrales_generan_tareas_sin_cobros(self):
		tipo_bimensual = TipoObligacion.objects.create(
			codigo='bimensual_test',
			nombre='Bimensual test',
			periodicidad=TipoObligacion.Periodicidad.BIMENSUAL,
			regla_vencimiento=TipoObligacion.ReglaVencimiento.MANUAL,
		)
		tipo_semestral = TipoObligacion.objects.create(
			codigo='semestral_test',
			nombre='Semestral test',
			periodicidad=TipoObligacion.Periodicidad.SEMESTRAL,
			regla_vencimiento=TipoObligacion.ReglaVencimiento.MANUAL,
		)
		ConfiguracionCliente.objects.create(
			cliente=self.cliente,
			tipo=tipo_bimensual,
			fecha_inicio=date(2026, 1, 1),
		)
		ConfiguracionCliente.objects.create(
			cliente=self.cliente,
			tipo=tipo_semestral,
			fecha_inicio=date(2026, 1, 1),
		)
		generar_obligaciones(TipoObligacion.Periodicidad.BIMENSUAL, 2026, 1)
		generar_obligaciones(TipoObligacion.Periodicidad.SEMESTRAL, 2026, 1)

		self.assertEqual(
			Obligacion.objects.filter(
				cliente=self.cliente,
				tipo__in=(tipo_bimensual, tipo_semestral),
			).count(),
			2,
		)
		self.assertEqual(Tarea.objects.filter(obligacion__cliente=self.cliente).count(), 2)
		self.assertFalse(CobroHonorario.objects.filter(cliente=self.cliente).exists())

	def test_configuracion_y_pantalla_se_integran_con_clientes(self):
		otro_cliente = Cliente.objects.create(
			nombre='Otro cliente sin seleccionar',
			nit='654321-2',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		ConfiguracionCliente.objects.create(
			cliente=otro_cliente,
			tipo=self.tipo,
			fecha_inicio=date(2026, 1, 1),
		)
		self.client.force_login(self.usuario)
		respuesta = self.client.post(reverse('obligaciones:configurar_cliente'), {
			'cliente_id': self.cliente.pk,
			'fecha_inicio': '2026-09-30',
			'tipos': [self.tipo.pk],
			'periodicidad': 'mensual',
			'anio': '2026',
			'periodo_numero': '9',
		})
		self.assertEqual(respuesta.status_code, 302)
		self.assertEqual(respuesta['Location'], f"{reverse('clientes:detalle', args=[self.cliente.pk])}#tab-obligaciones")
		ficha = self.client.get(reverse('clientes:detalle', args=[self.cliente.pk]))
		self.assertContains(ficha, 'Obligaciones Mensuales')
		self.assertContains(ficha, 'Obligaciones Bimensuales')
		self.assertContains(ficha, 'Obligaciones Trimestrales')
		self.assertContains(ficha, 'Obligaciones Semestrales')
		self.assertContains(ficha, 'Obligaciones Anuales')
		self.assertTrue(ConfiguracionCliente.objects.filter(cliente=self.cliente, tipo=self.tipo, activa=True).exists())
		self.assertTrue(Obligacion.objects.filter(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=9,
		).exists())
		self.assertFalse(Obligacion.objects.filter(cliente=otro_cliente).exists())
		respuesta = self.client.get(reverse('obligaciones:index'), {
			'periodicidad': 'mensual', 'anio': 2026, 'periodo_numero': 9, 'config_cliente': self.cliente.pk,
		})
		self.assertEqual(respuesta.status_code, 200)
		self.assertNotContains(respuesta, 'Obligaciones aplicables')

	def test_listado_inicia_con_filtros_todos_y_muestra_todos_los_periodos(self):
		Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=9,
			periodo_inicio=date(2026, 9, 1),
			periodo_fin=date(2026, 9, 30),
		)
		tipo_anual = TipoObligacion.objects.get(codigo='iue_500')
		Obligacion.objects.create(
			cliente=self.cliente,
			tipo=tipo_anual,
			anio=2025,
			periodo_numero=0,
			periodo_inicio=date(2025, 1, 1),
			periodo_fin=date(2025, 12, 31),
		)
		self.client.force_login(self.usuario)
		respuesta = self.client.get(reverse('obligaciones:index'))
		self.assertEqual(respuesta.status_code, 200)
		self.assertEqual(respuesta.context['periodicidad'], '')
		self.assertEqual(respuesta.context['anio'], '')
		self.assertEqual(respuesta.context['periodo_numero'], '')
		self.assertEqual(respuesta.context['total_periodo'], 2)

	def test_filtros_buscan_cliente_por_nombre_nit_y_tipo_de_obligacion(self):
		otro_cliente = Cliente.objects.create(
			nombre='Empresa secundaria',
			nit='987654-3',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		tipo_anual = TipoObligacion.objects.get(codigo='iue_500')
		obligaciones = [
			Obligacion.objects.create(
				cliente=self.cliente,
				tipo=self.tipo,
				anio=2026,
				periodo_numero=9,
				periodo_inicio=date(2026, 9, 1),
				periodo_fin=date(2026, 9, 30),
			),
			Obligacion.objects.create(
				cliente=otro_cliente,
				tipo=tipo_anual,
				anio=2025,
				periodo_numero=0,
				periodo_inicio=date(2025, 1, 1),
				periodo_fin=date(2025, 12, 31),
			),
		]
		self.client.force_login(self.usuario)

		for consulta, esperada in (
			({'q': 'Cliente integrado'}, obligaciones[0]),
			({'q': '987654'}, obligaciones[1]),
			({'tipo': str(tipo_anual.pk)}, obligaciones[1]),
			({'periodicidad': 'anual', 'periodo_numero': '0'}, obligaciones[1]),
		):
			respuesta = self.client.get(reverse('obligaciones:index'), consulta)
			self.assertEqual(respuesta.status_code, 200)
			self.assertEqual(list(respuesta.context['page_obj'].object_list), [esperada])

		respuesta = self.client.get(reverse('obligaciones:index'))
		self.assertContains(respuesta, 'Buscar cliente por nombre o NIT')
		self.assertContains(respuesta, 'name="tipo"')
		self.assertContains(respuesta, 'select name="anio"')
		self.assertNotContains(respuesta, 'name="cliente"')
		self.assertNotContains(respuesta, '>Filtrar<')
		self.assertNotContains(respuesta, 'CONFIGURACIÓN POR CLIENTE')

	def test_listado_ordena_por_ultimo_digito_numerico_del_nit(self):
		obligaciones_por_digito = {}
		for digito in reversed(range(10)):
			cliente = Cliente.objects.create(
				nombre=f'Cliente {digito}',
				nit=f'NIT-{digito}-',
				actividad=Cliente.Actividad.COMERCIAL,
			)
			obligaciones_por_digito[digito] = Obligacion.objects.create(
				cliente=cliente,
				tipo=self.tipo,
				anio=2026,
				periodo_numero=1,
				periodo_inicio=date(2026, 1, 1),
				periodo_fin=date(2026, 1, 31),
			)
		cliente_sin_nit = Cliente.objects.create(
			nombre='Cliente sin NIT',
			nit='',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		obligacion_sin_nit = Obligacion.objects.create(
			cliente=cliente_sin_nit,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=1,
			periodo_inicio=date(2026, 1, 1),
			periodo_fin=date(2026, 1, 31),
		)
		self.client.force_login(self.usuario)

		respuesta = self.client.get(reverse('obligaciones:index'))

		self.assertEqual(
			list(respuesta.context['page_obj'].object_list),
			[obligaciones_por_digito[d] for d in range(10)] + [obligacion_sin_nit],
		)

	def test_generar_view_crea_periodo_configurado(self):
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		self.client.force_login(self.usuario)
		respuesta = self.client.post(reverse('obligaciones:generar'), {
			'periodicidad': 'mensual', 'anio': '2026', 'periodo_numero': '8', 'alcance': 'todos',
		})
		self.assertEqual(respuesta.status_code, 302)
		self.assertEqual(Obligacion.objects.filter(cliente=self.cliente, tipo=self.tipo).count(), 1)

	def test_generar_view_permite_limitarse_a_un_cliente(self):
		otro_cliente = Cliente.objects.create(
			nombre='Empresa secundaria',
			nit='987654-3',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		ConfiguracionCliente.objects.create(cliente=otro_cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		self.client.force_login(self.usuario)

		respuesta = self.client.post(reverse('obligaciones:generar'), {
			'periodicidad': 'mensual',
			'anio': '2026',
			'periodo_numero': '8',
			'alcance': 'cliente',
			'cliente_id': self.cliente.pk,
		})

		self.assertEqual(respuesta.status_code, 302)
		self.assertEqual(respuesta['Location'], reverse('obligaciones:index'))
		self.assertEqual(Obligacion.objects.filter(cliente=self.cliente).count(), 1)
		self.assertFalse(Obligacion.objects.filter(cliente=otro_cliente).exists())
		listado = self.client.get(respuesta['Location'])
		self.assertContains(listado, 'Cliente integrado')

	def test_no_permite_eliminar_obligacion_con_cobro_y_conserva_tarea_vinculada(self):
		cobro = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
			anio=2026,
			periodo_numero=8,
			concepto='Honorario agosto',
			monto_total='100.00',
		)
		obligacion = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			cobro=cobro,
			anio=2026,
			periodo_numero=8,
			periodo_inicio=date(2026, 8, 1),
			periodo_fin=date(2026, 8, 31),
		)
		tarea = Tarea.objects.create(obligacion=obligacion)
		self.client.force_login(self.usuario)
		listado = self.client.get(reverse('obligaciones:index'))
		self.assertContains(listado, 'Tiene un cobro de honorarios vinculado.')
		self.assertNotContains(listado, 'data-open-obligation-delete')
		self.assertNotContains(listado, 'onsubmit="return confirm(')
		volver = f"{reverse('obligaciones:index')}?anio=2026"

		respuesta = self.client.post(
			reverse('obligaciones:eliminar', args=[obligacion.pk]),
			{'volver': volver},
			follow=True,
		)

		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'Tiene un cobro de honorarios vinculado.')
		self.assertTrue(Obligacion.objects.filter(pk=obligacion.pk).exists())
		self.assertTrue(Tarea.objects.filter(pk=tarea.pk).exists())
		self.assertTrue(CobroHonorario.objects.filter(pk=cobro.pk).exists())
		self.assertTrue(cobro.obligaciones.filter(pk=obligacion.pk).exists())

	def test_eliminar_obligacion_sin_cobro_ni_actividad_elimina_su_tarea(self):
		obligacion = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=8,
			periodo_inicio=date(2026, 8, 1),
			periodo_fin=date(2026, 8, 31),
		)
		tarea = Tarea.objects.create(obligacion=obligacion)
		self.client.force_login(self.usuario)

		respuesta = self.client.post(
			reverse('obligaciones:eliminar', args=[obligacion.pk]),
			{'volver': reverse('obligaciones:index')},
		)

		self.assertRedirects(respuesta, reverse('obligaciones:index'), fetch_redirect_response=False)
		self.assertFalse(Obligacion.objects.filter(pk=obligacion.pk).exists())
		self.assertFalse(Tarea.objects.filter(pk=tarea.pk).exists())

	def test_no_permite_eliminar_obligacion_con_actividad_en_la_tarea(self):
		obligacion = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=8,
			periodo_inicio=date(2026, 8, 1),
			periodo_fin=date(2026, 8, 31),
		)
		tarea = Tarea.objects.create(obligacion=obligacion, observaciones='Se inició la revisión.')
		self.client.force_login(self.usuario)

		respuesta = self.client.post(
			reverse('obligaciones:eliminar', args=[obligacion.pk]),
			{'volver': reverse('obligaciones:index')},
			follow=True,
		)

		self.assertContains(respuesta, 'La tarea tiene comentarios o notas.')
		self.assertTrue(Obligacion.objects.filter(pk=obligacion.pk).exists())
		self.assertTrue(Tarea.objects.filter(pk=tarea.pk).exists())

	def test_no_permite_eliminar_tarea_con_historial_antiguo_de_evidencia(self):
		obligacion = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=8,
			periodo_inicio=date(2026, 8, 1),
			periodo_fin=date(2026, 8, 31),
		)
		tarea = Tarea.objects.create(obligacion=obligacion)
		EntradaHistorial.objects.create(
			cliente=self.cliente,
			tipo_accion=EntradaHistorial.TipoAccion.DOCUMENTO,
			seccion=EntradaHistorial.Seccion.DOCUMENTOS,
			referencia=tarea.titulo,
			titulo=f'Evidencia eliminada de tarea: {tarea.titulo}',
		)
		self.client.force_login(self.usuario)

		listado = self.client.get(reverse('obligaciones:index'))
		self.assertContains(listado, 'La tarea tiene evidencia registrada en su historial.')
		self.assertContains(listado, 'Eliminar filtradas (0 de 1)')

		respuesta = self.client.post(
			reverse('obligaciones:eliminar', args=[obligacion.pk]),
			{'volver': reverse('obligaciones:index')},
			follow=True,
		)

		self.assertContains(respuesta, 'La tarea tiene evidencia registrada en su historial.')
		self.assertTrue(Obligacion.objects.filter(pk=obligacion.pk).exists())
		self.assertTrue(Tarea.objects.filter(pk=tarea.pk).exists())

	def test_eliminar_obligaciones_seleccionadas_solo_elimina_las_marcadas(self):
		seleccionada = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=8,
			periodo_inicio=date(2026, 8, 1),
			periodo_fin=date(2026, 8, 31),
		)
		no_seleccionada = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=9,
			periodo_inicio=date(2026, 9, 1),
			periodo_fin=date(2026, 9, 30),
		)
		tarea = Tarea.objects.create(obligacion=seleccionada)
		self.client.force_login(self.usuario)
		volver = f"{reverse('obligaciones:index')}?anio=2026&periodicidad=mensual"
		listado = self.client.get(reverse('obligaciones:index'), {'anio': '2026', 'periodicidad': 'mensual'})
		self.assertContains(listado, 'data-obligation-select-all')
		self.assertContains(listado, 'name="obligacion_ids"')
		self.assertContains(listado, 'Eliminar filtradas (2 de 2)')

		respuesta = self.client.post(reverse('obligaciones:eliminar_masivo'), {
			'modo': 'seleccionadas',
			'obligacion_ids': [str(seleccionada.pk)],
			'anio': '2026',
			'periodicidad': 'mensual',
			'volver': volver,
		})

		self.assertRedirects(respuesta, volver, fetch_redirect_response=False)
		self.assertFalse(Obligacion.objects.filter(pk=seleccionada.pk).exists())
		self.assertFalse(Tarea.objects.filter(pk=tarea.pk).exists())
		self.assertTrue(Obligacion.objects.filter(pk=no_seleccionada.pk).exists())
		self.assertTrue(EntradaHistorial.objects.filter(
			cliente=self.cliente,
			titulo=f'Obligación eliminada: {self.tipo.nombre}',
		).exists())

	def test_eliminar_resultados_filtrados_incluye_todas_las_paginas_y_respeta_filtros(self):
		obligaciones_filtradas = []
		cobro_asociado = None
		tarea_asociada = None
		tarea_con_actividad = None
		for numero_cliente in range(41):
			cliente = Cliente.objects.create(
				nombre=f'Cliente masivo {numero_cliente:02d}',
				nit=f'BULK-{numero_cliente:04d}',
				actividad=Cliente.Actividad.COMERCIAL,
			)
			if numero_cliente == 0:
				cobro_asociado = CobroHonorario.objects.create(
					cliente=cliente,
					periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
					anio=2026,
					periodo_numero=9,
					concepto='Cobro conservado',
					monto_total='100.00',
				)
			obligacion = Obligacion.objects.create(
				cliente=cliente,
				tipo=self.tipo,
				cobro=cobro_asociado if numero_cliente == 0 else None,
				anio=2026,
				periodo_numero=9,
				periodo_inicio=date(2026, 9, 1),
				periodo_fin=date(2026, 9, 30),
			)
			obligaciones_filtradas.append(obligacion)
			if numero_cliente == 0:
				tarea_asociada = Tarea.objects.create(obligacion=obligacion)
			elif numero_cliente == 1:
				tarea_con_actividad = Tarea.objects.create(
					obligacion=obligacion,
					observaciones='Revisión iniciada.',
				)

		cliente_no_coincidente = Cliente.objects.create(
			nombre='Cliente masivo de otro año',
			nit='BULK-9999',
			actividad=Cliente.Actividad.COMERCIAL,
		)
		obligacion_no_coincidente = Obligacion.objects.create(
			cliente=cliente_no_coincidente,
			tipo=self.tipo,
			anio=2025,
			periodo_numero=9,
			periodo_inicio=date(2025, 9, 1),
			periodo_fin=date(2025, 9, 30),
		)
		self.client.force_login(self.usuario)
		volver = f"{reverse('obligaciones:index')}?q=Cliente%20masivo&anio=2026&periodicidad=mensual&periodo_numero=9&tipo={self.tipo.pk}&estado=pendiente&pagina=2"
		listado_filtrado = self.client.get(reverse('obligaciones:index'), {
			'q': 'Cliente masivo',
			'anio': '2026',
			'periodicidad': 'mensual',
			'periodo_numero': '9',
			'tipo': self.tipo.pk,
			'estado': Obligacion.Estado.PENDIENTE,
		})
		self.assertContains(listado_filtrado, 'Eliminar filtradas (39 de 41)')

		respuesta = self.client.post(reverse('obligaciones:eliminar_masivo'), {
			'modo': 'filtradas',
			'q': 'Cliente masivo',
			'anio': '2026',
			'periodicidad': 'mensual',
			'periodo_numero': '9',
			'tipo': str(self.tipo.pk),
			'estado': Obligacion.Estado.PENDIENTE,
			'volver': volver,
		})

		self.assertRedirects(respuesta, volver, fetch_redirect_response=False)
		self.assertEqual(
			Obligacion.objects.filter(pk__in=[obligacion.pk for obligacion in obligaciones_filtradas]).count(),
			2,
		)
		self.assertTrue(Obligacion.objects.filter(pk=obligaciones_filtradas[0].pk).exists())
		self.assertTrue(Obligacion.objects.filter(pk=obligaciones_filtradas[1].pk).exists())
		self.assertTrue(Obligacion.objects.filter(pk=obligacion_no_coincidente.pk).exists())
		self.assertTrue(Tarea.objects.filter(pk=tarea_asociada.pk).exists())
		self.assertTrue(Tarea.objects.filter(pk=tarea_con_actividad.pk).exists())
		cobro_asociado.refresh_from_db()
		self.assertTrue(cobro_asociado.obligaciones.filter(pk=obligaciones_filtradas[0].pk).exists())
		self.assertEqual(EntradaHistorial.objects.filter(
			cliente__nombre__startswith='Cliente masivo',
			titulo=f'Obligación eliminada: {self.tipo.nombre}',
		).count(), 39)

	def test_menu_y_paginas_separan_tipos_y_feriados_del_calendario(self):
		self.client.force_login(self.usuario)
		respuesta = self.client.get(reverse('obligaciones:index'))
		self.assertContains(respuesta, 'Tipos de obligaciones')
		self.assertContains(respuesta, 'Días no laborables')
		self.assertContains(respuesta, 'data-nav-group-toggle')
		self.assertContains(respuesta, 'aria-expanded="true"')
		self.assertContains(respuesta, 'id="modal-obligation-generation"')
		self.assertContains(respuesta, 'data-generation-frequency')
		self.assertContains(respuesta, 'data-generation-scope')
		self.assertContains(respuesta, 'Todos los clientes')
		self.assertContains(respuesta, 'Un cliente')
		self.assertContains(respuesta, 'id="obligation-delete-modal"')
		self.assertNotContains(respuesta, 'admin:obligaciones_tipoobligacion_changelist')

		tipos = self.client.get(reverse('obligaciones:tipos'))
		feriados = self.client.get(reverse('obligaciones:feriados'))
		self.assertContains(tipos, 'Crear tipo de obligación')
		self.assertContains(tipos, 'nav-group--active')
		self.assertContains(tipos, 'tipo-delete-modal')
		self.assertContains(tipos, 'name="frecuencia"')
		self.assertContains(tipos, 'data-live-filters')
		self.assertNotContains(tipos, 'type="submit">Buscar</button>')
		self.assertContains(feriados, 'Registrar día no laborable')
		self.assertContains(feriados, 'feriado-delete-modal')
		self.assertContains(feriados, 'data-live-filters')
		self.assertNotContains(feriados, 'type="submit">Buscar</button>')

	def test_filtro_de_frecuencia_en_tipos_y_filtros_de_feriados(self):
		self.client.force_login(self.usuario)
		tipos_anuales = TipoObligacion.objects.filter(periodicidad=TipoObligacion.Periodicidad.ANUAL)
		respuesta_tipos = self.client.get(reverse('obligaciones:tipos'), {'frecuencia': 'anual'})
		self.assertEqual(
			set(respuesta_tipos.context['page_obj'].object_list),
			set(tipos_anuales),
		)
		self.assertEqual(respuesta_tipos.context['frecuencia_filtro'], 'anual')

		feriado_2025 = DiaNoLaborable.objects.create(fecha=date(2025, 1, 1), descripcion='Año nuevo')
		DiaNoLaborable.objects.create(fecha=date(2026, 1, 1), descripcion='Año nuevo')
		respuesta_feriados = self.client.get(reverse('obligaciones:feriados'), {
			'q': 'nuevo',
			'anio': '2025',
		})
		self.assertEqual(list(respuesta_feriados.context['page_obj'].object_list), [feriado_2025])

	def test_catalogo_inicial_incluye_nuevas_obligaciones(self):
		self.assertEqual(
			set(TipoObligacion.objects.filter(
				codigo__in=('bancarizacion', 'formulario_608', 'informacion_hotelera', 'informacion_construccion')
			).values_list('codigo', 'periodicidad')),
			{
				('bancarizacion', 'mensual'),
				('formulario_608', 'mensual'),
				('informacion_hotelera', 'bimensual'),
				('informacion_construccion', 'semestral'),
			},
		)

	def test_periodos_bimensuales_y_semestrales_se_generan_desde_el_panel(self):
		self.client.force_login(self.usuario)
		for periodicidad, numero in (('bimensual', 1), ('semestral', 1)):
			tipo = TipoObligacion.objects.get(periodicidad=periodicidad)
			ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=tipo, fecha_inicio=date(2026, 1, 1))
			respuesta = self.client.post(reverse('obligaciones:generar'), {
				'periodicidad': periodicidad, 'anio': '2026', 'periodo_numero': str(numero),
			})
			self.assertEqual(respuesta.status_code, 302)
			self.assertTrue(Obligacion.objects.filter(
				cliente=self.cliente, tipo=tipo, anio=2026, periodo_numero=numero,
			).exists())

	def test_crea_y_edita_tipo_desde_la_interfaz(self):
		self.client.force_login(self.usuario)
		respuesta = self.client.post(reverse('obligaciones:crear_tipo'), {
			'nombre': 'Formulario extra',
			'periodicidad': 'mensual',
			'regla_vencimiento': 'dia_fijo',
			'dia_vencimiento': '12',
			'meses_despues_periodo': '1',
			'activa': 'on',
		})
		self.assertEqual(respuesta.status_code, 302)
		tipo = TipoObligacion.objects.get(codigo='formulario-extra')
		self.assertEqual(tipo.dia_vencimiento, 12)

		respuesta = self.client.post(reverse('obligaciones:editar_tipo', args=(tipo.pk,)), {
			'codigo': tipo.codigo,
			'nombre': 'Formulario extra mensual',
			'periodicidad': 'mensual',
			'regla_vencimiento': 'dia_fijo',
			'dia_vencimiento': '14',
			'meses_despues_periodo': '1',
			'activa': 'on',
		})
		self.assertEqual(respuesta.status_code, 302)
		tipo.refresh_from_db()
		self.assertEqual(tipo.nombre, 'Formulario extra mensual')
		self.assertEqual(tipo.dia_vencimiento, 14)

	def test_modales_de_tipo_tienen_campos_y_datos_para_edicion_y_detalle(self):
		self.client.force_login(self.usuario)
		respuesta = self.client.get(reverse('obligaciones:tipos'))
		self.assertContains(respuesta, 'name="codigo" maxlength="40" readonly')
		self.assertContains(respuesta, 'data-tipo-edit="configurations"')
		self.assertContains(respuesta, 'data-tipo-edit="obligations"')
		self.assertContains(respuesta, 'data-tipo-detail="frequency"')
		self.assertContains(respuesta, f'data-code="{self.tipo.codigo}"')
		self.assertContains(respuesta, f'data-frequency="{self.tipo.periodicidad}"')
		self.assertContains(respuesta, f'data-rule="{self.tipo.regla_vencimiento}"')

	def test_no_permite_eliminar_tipo_asignado_y_permita_desactivar(self):
		ConfiguracionCliente.objects.create(cliente=self.cliente, tipo=self.tipo, fecha_inicio=date(2026, 1, 1))
		self.client.force_login(self.usuario)
		respuesta = self.client.post(reverse('obligaciones:eliminar_tipo', args=(self.tipo.pk,)))
		self.assertEqual(respuesta.status_code, 302)
		self.assertTrue(TipoObligacion.objects.filter(pk=self.tipo.pk).exists())

		respuesta = self.client.post(reverse('obligaciones:cambiar_estado_tipo', args=(self.tipo.pk,)))
		self.assertEqual(respuesta.status_code, 302)
		self.tipo.refresh_from_db()
		self.assertFalse(self.tipo.activa)

		tipo_sin_uso = TipoObligacion.objects.create(
			codigo='tipo_sin_uso',
			nombre='Tipo sin uso',
			periodicidad=TipoObligacion.Periodicidad.MENSUAL,
		)
		respuesta = self.client.post(reverse('obligaciones:eliminar_tipo', args=(tipo_sin_uso.pk,)))
		self.assertEqual(respuesta.status_code, 302)
		self.assertFalse(TipoObligacion.objects.filter(pk=tipo_sin_uso.pk).exists())

	def test_gestiona_feriados_desde_la_interfaz(self):
		self.client.force_login(self.usuario)
		respuesta = self.client.post(reverse('obligaciones:crear_dia_no_laborable'), {
			'fecha': '2026-12-25', 'descripcion': 'Navidad',
		})
		self.assertEqual(respuesta.status_code, 302)
		dia = DiaNoLaborable.objects.get(fecha=date(2026, 12, 25))
		respuesta = self.client.post(reverse('obligaciones:eliminar_dia_no_laborable', args=(dia.pk,)))
		self.assertEqual(respuesta.status_code, 302)
		self.assertFalse(DiaNoLaborable.objects.filter(pk=dia.pk).exists())

	def test_edita_dia_no_laborable_y_rechaza_fecha_duplicada(self):
		dia = DiaNoLaborable.objects.create(fecha=date(2026, 12, 25), descripcion='Navidad')
		DiaNoLaborable.objects.create(fecha=date(2026, 12, 26), descripcion='Feriado existente')
		self.client.force_login(self.usuario)

		respuesta = self.client.post(reverse('obligaciones:editar_dia_no_laborable', args=(dia.pk,)), {
			'fecha': '2026-12-26',
			'descripcion': 'Fecha duplicada',
		})
		self.assertEqual(respuesta.status_code, 302)
		dia.refresh_from_db()
		self.assertEqual(dia.fecha, date(2026, 12, 25))

		respuesta = self.client.post(reverse('obligaciones:editar_dia_no_laborable', args=(dia.pk,)), {
			'fecha': '2026-12-27',
			'descripcion': 'Feriado actualizado',
		})
		self.assertEqual(respuesta.status_code, 302)
		dia.refresh_from_db()
		self.assertEqual((dia.fecha, dia.descripcion), (date(2026, 12, 27), 'Feriado actualizado'))
