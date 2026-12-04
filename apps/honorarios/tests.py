from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.clientes.models import Cliente

from .models import CobroHonorario, DetalleCobroHonorario, PagoHonorario, TarifaCliente
from .services import generar_honorarios_mensuales, generar_seprec_anual


@override_settings(STORAGES={
	'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
	'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
})
class AmortizacionCobrosTests(TestCase):
	def setUp(self):
		self.admin = get_user_model().objects.create_superuser(username='admin_ingresos', password='ClaveLocal123!')
		self.cliente = Cliente.objects.create(nombre='Cliente para cobros', nit='COBRO-01')
		self.cobro = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
			anio=2026,
			periodo_numero=10,
			concepto='Trabajo extra de prueba',
			monto_base='100.00',
			monto_total='100.00',
			fecha_vencimiento=date(2026, 10, 31),
		)
		self.client.force_login(self.admin)

	def test_registra_abonos_y_actualiza_saldo_del_cobro(self):
		respuesta = self.client.post(reverse('honorarios:registrar_pago'), {
			'cobro_id': self.cobro.pk,
			'monto': '40.00',
			'fecha_pago': '2026-10-08',
			'metodo_pago': PagoHonorario.MetodoPago.EFECTIVO,
			'volver': reverse('ingresos:index'),
		})
		self.assertRedirects(respuesta, reverse('ingresos:index'))
		self.cobro.refresh_from_db()
		self.assertEqual(self.cobro.estado, CobroHonorario.Estado.PARCIAL)
		self.assertEqual(self.cobro.saldo_pendiente, 60)

	def test_rechaza_amortizacion_mayor_al_saldo_pendiente(self):
		respuesta = self.client.post(reverse('honorarios:registrar_pago'), {
			'cobro_id': self.cobro.pk,
			'monto': '100.01',
			'fecha_pago': '2026-10-08',
			'metodo_pago': PagoHonorario.MetodoPago.EFECTIVO,
			'volver': reverse('ingresos:index'),
		})
		self.assertRedirects(respuesta, reverse('ingresos:index'))
		self.assertFalse(PagoHonorario.objects.filter(cobro=self.cobro).exists())
		self.cobro.refresh_from_db()
		self.assertEqual(self.cobro.estado, CobroHonorario.Estado.PENDIENTE)

	def test_honorarios_crea_cobros_pero_deja_los_abonos_en_ingresos(self):
		respuesta = self.client.get(reverse('honorarios:index'))
		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'Cobro extra')
		self.assertContains(respuesta, 'Generar mes')
		self.assertNotContains(respuesta, 'modal-registrar-pago')
		self.assertNotContains(respuesta, 'Cobrar</button>')

	def test_generacion_mensual_no_incluye_servicios_puntuales_del_tarifario(self):
		TarifaCliente.objects.create(
			cliente=self.cliente,
			monto_mensual='500.00',
			extra_gestora='20.00',
			extra_ministerio='30.00',
			extra_caja='10.00',
		)
		generar_honorarios_mensuales(2026, 11, usuario=self.admin, incluir_cero=False)
		cobro = CobroHonorario.objects.get(cliente=self.cliente, anio=2026, periodo_numero=11)
		self.assertEqual(cobro.tipo_ingreso, CobroHonorario.TipoIngreso.RECURRENTE)
		self.assertEqual(str(cobro.monto_total), '500.00')
		self.assertEqual(cobro.monto_extras, 0)
		self.assertEqual(cobro.detalles.count(), 1)
		self.assertEqual(sum((detalle.monto for detalle in cobro.detalles.all())), cobro.monto_total)

	def test_genera_seprec_anual_solo_una_vez_y_como_ingreso_recurrente(self):
		TarifaCliente.objects.create(cliente=self.cliente, monto_anual='200.00', extra_seprec='150.00')
		primera = generar_seprec_anual(2026, usuario=self.admin)
		segunda = generar_seprec_anual(2026, usuario=self.admin)
		cobro = CobroHonorario.objects.get(cliente=self.cliente, periodo_tipo=CobroHonorario.Periodicidad.ANUAL)
		self.assertEqual(primera['creados'], 1)
		self.assertEqual(segunda['existentes'], 1)
		self.assertEqual(cobro.tipo_ingreso, CobroHonorario.TipoIngreso.RECURRENTE)
		self.assertEqual(str(cobro.monto_total), '350.00')
		self.assertTrue(cobro.detalles.filter(tipo_servicio=DetalleCobroHonorario.TipoServicio.SEPREC, monto='150.00').exists())

	def test_registra_tramite_como_ingreso_extraordinario(self):
		respuesta = self.client.post(reverse('honorarios:crear_cobro_manual'), {
			'cliente_id': self.cliente.pk,
			'tipo_ingreso': CobroHonorario.TipoIngreso.RECURRENTE,
			'periodo_tipo': CobroHonorario.Periodicidad.MENSUAL,
			'tipo_servicio': DetalleCobroHonorario.TipoServicio.CERTIFICADO,
			'concepto': 'Certificado de impuestos',
			'monto_total': '80.00',
		})
		self.assertEqual(respuesta.status_code, 302)
		cobro = CobroHonorario.objects.get(concepto='Certificado de impuestos')
		self.assertEqual(cobro.tipo_ingreso, CobroHonorario.TipoIngreso.EXTRAORDINARIO)
		self.assertEqual(cobro.periodo_tipo, CobroHonorario.Periodicidad.EXTRA)
		self.assertEqual(cobro.detalles.get().tipo_servicio, DetalleCobroHonorario.TipoServicio.CERTIFICADO)
		honorarios = self.client.get(reverse('honorarios:index'))
		ingresos = self.client.get(reverse('ingresos:index'))
		self.assertContains(honorarios, 'class="cobro-row--extraordinario"')
		self.assertContains(ingresos, 'class="cobro-row--extraordinario"')
		self.assertNotContains(honorarios, 'name="periodo_tipo"')

	def test_servicios_puntuales_aparecen_y_se_aceptan_en_cobros_extra(self):
		servicios_puntuales = (
			(DetalleCobroHonorario.TipoServicio.BANCARIZACION, 'Bancarización'),
			(DetalleCobroHonorario.TipoServicio.GESTORA, 'Gestora'),
			(DetalleCobroHonorario.TipoServicio.MINISTERIO, 'Ministerio'),
			(DetalleCobroHonorario.TipoServicio.CAJA, 'Caja de Salud'),
			(DetalleCobroHonorario.TipoServicio.OTRO, 'Otros'),
		)
		pagina_honorarios = self.client.get(reverse('honorarios:index'))
		pagina_cliente = self.client.get(reverse('clientes:detalle', args=[self.cliente.pk]))
		for pagina in (pagina_honorarios, pagina_cliente):
			for tipo_servicio, etiqueta in servicios_puntuales:
				self.assertContains(pagina, f'value="{tipo_servicio}"')
				self.assertContains(pagina, etiqueta)
		opciones_otros = [
			(etiqueta, valor)
			for valor, etiqueta in pagina_honorarios.context['servicios_cobro']
			if etiqueta.lower().startswith('otro')
		]
		self.assertEqual(opciones_otros, [('Otros', DetalleCobroHonorario.TipoServicio.OTRO)])
		self.assertEqual(
			pagina_honorarios.context['servicios_cobro'][-1][0],
			DetalleCobroHonorario.TipoServicio.OTRO,
		)

		for tipo_servicio, etiqueta in servicios_puntuales:
			concepto = f'{etiqueta} puntual'
			respuesta = self.client.post(reverse('honorarios:crear_cobro_manual'), {
				'cliente_id': self.cliente.pk,
				'tipo_servicio': tipo_servicio,
				'concepto': concepto,
				'monto_total': '25.00',
			})
			self.assertEqual(respuesta.status_code, 302)
			detalle = DetalleCobroHonorario.objects.get(cobro__concepto=concepto)
			self.assertEqual(detalle.tipo_servicio, tipo_servicio)
			self.assertEqual(detalle.cobro.tipo_ingreso, CobroHonorario.TipoIngreso.EXTRAORDINARIO)

	def test_ficha_cliente_separa_cobros_extraordinarios(self):
		self.cobro.refresh_from_db()
		extraordinario = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
			tipo_ingreso=CobroHonorario.TipoIngreso.EXTRAORDINARIO,
			anio=2026,
			periodo_numero=11,
			concepto='Certificado extraordinario',
			monto_total='80.00',
		)

		ficha = self.client.get(reverse('clientes:detalle', args=[self.cliente.pk]))

		self.assertContains(ficha, 'Cuentas por cobrar de obligaciones y honorarios')
		self.assertContains(ficha, 'Cobros extraordinarios')
		self.assertNotContains(ficha, 'name="periodo_tipo"')
		self.assertEqual(list(ficha.context['cobros_honorarios']), [self.cobro])
		self.assertEqual(list(ficha.context['cobros_extraordinarios']), [extraordinario])

	def test_guarda_tarifa_y_la_muestra_en_la_ficha_del_cliente(self):
		respuesta = self.client.post(reverse('honorarios:guardar_tarifa', args=[self.cliente.pk]), {
			'monto_mensual': '750.00',
			'monto_bimensual': '900.00',
			'monto_trimestral': '1200.00',
			'monto_semestral': '1600.00',
			'monto_anual': '1800.00',
			'extra_bancarizacion': '25.00',
			'extra_gestora': '30.00',
			'extra_ministerio': '0.00',
			'extra_caja': '0.00',
			'extra_otros': '0.00',
			'extra_seprec': '55.00',
			'observaciones': 'Acuerdo vigente',
		})
		self.assertRedirects(respuesta, f"{reverse('clientes:detalle', args=[self.cliente.pk])}#tab-honorarios", fetch_redirect_response=False)
		ficha = self.client.get(reverse('clientes:detalle', args=[self.cliente.pk]))
		self.assertContains(ficha, 'value="750.00"')
		self.assertContains(ficha, 'value="900.00"')
		self.assertContains(ficha, 'value="1600.00"')
		self.assertContains(ficha, 'value="55.00"')
		self.assertContains(ficha, 'Acuerdo vigente')
		for campo in ('extra_bancarizacion', 'extra_gestora', 'extra_ministerio', 'extra_caja', 'extra_otros'):
			self.assertNotContains(ficha, f'name="{campo}"')
		tarifa = TarifaCliente.objects.get(cliente=self.cliente)
		self.assertEqual(tarifa.monto_bimensual, 900)
		self.assertEqual(tarifa.monto_semestral, 1600)
		self.assertEqual(tarifa.extra_bancarizacion, 0)

	def test_ficha_cliente_muestra_total_amortizado_y_saldo_de_cobros(self):
		self.cobro.refresh_from_db()
		PagoHonorario.objects.create(
			cobro=self.cobro,
			monto='40.00',
			fecha_pago=date(2026, 10, 8),
		)

		ficha = self.client.get(reverse('clientes:detalle', args=[self.cliente.pk]))

		self.assertContains(ficha, '<th>Total</th>', html=True)
		self.assertContains(ficha, '<th>Amortizado</th>', html=True)
		self.assertContains(ficha, '<th>Saldo</th>', html=True)
		self.assertContains(ficha, 'Bs 100,00')
		self.assertContains(ficha, 'Bs 40,00')
		self.assertContains(ficha, 'Bs 60,00')

	def test_crea_cobro_desde_la_ficha_y_lo_muestra_al_volver(self):
		url_ficha = reverse('clientes:detalle', args=[self.cliente.pk])
		self.assertContains(self.client.get(url_ficha), 'modal-crear-cobro')
		respuesta = self.client.post(reverse('honorarios:crear_cobro_manual'), {
			'cliente_id': self.cliente.pk,
			'periodo_tipo': CobroHonorario.Periodicidad.EXTRA,
			'tipo_ingreso': CobroHonorario.TipoIngreso.EXTRAORDINARIO,
			'tipo_servicio': DetalleCobroHonorario.TipoServicio.TRAMITE,
			'concepto': 'Trámite registrado desde ficha',
			'monto_total': '320.00',
			'volver': f'{url_ficha}#tab-honorarios',
		})
		self.assertRedirects(respuesta, f'{url_ficha}#tab-honorarios', fetch_redirect_response=False)
		ficha = self.client.get(url_ficha)
		self.assertContains(ficha, 'Trámite registrado desde ficha')
		self.assertContains(ficha, 'Bs 320.00')