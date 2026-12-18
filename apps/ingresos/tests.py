from datetime import date
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse

from apps.clientes.models import Cliente
from apps.honorarios.models import CobroHonorario, PagoHonorario, ReciboIngreso


class IngresosTests(TestCase):
	def setUp(self):
		self.admin = get_user_model().objects.create_superuser(username='admin_ingresos_page', password='ClaveLocal123!')
		self.cliente = Cliente.objects.create(nombre='Empresa de ingresos', nit='ING-001')
		self.cobro = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
			anio=2026,
			periodo_numero=10,
			concepto='Honorarios octubre',
			monto_base=Decimal('300.00'),
			monto_total=Decimal('300.00'),
			fecha_vencimiento=date(2026, 10, 28),
		)
		PagoHonorario.objects.create(
			cobro=self.cobro,
			monto=Decimal('100.00'),
			fecha_pago=date(2026, 10, 8),
			numero_recibo='REC-ING-01',
			metodo_pago=PagoHonorario.MetodoPago.EFECTIVO,
			observaciones='Abono recibido en ventanilla',
			registrado_por=self.admin,
		)
		self.client.force_login(self.admin)

	def test_muestra_ingresos_recibidos_y_saldo_pendiente_separados(self):
		respuesta = self.client.get(reverse('ingresos:index'), {'anio': 2026})
		self.assertEqual(respuesta.status_code, 200)
		self.assertEqual(respuesta.context['total_ingresos_anio'], 100)
		self.assertEqual(respuesta.context['total_pendiente'], 200)
		self.assertContains(respuesta, 'REC-ING-01')
		self.assertContains(respuesta, 'Honorarios octubre')
		self.assertContains(respuesta, '08/10/2026')
		self.assertContains(respuesta, 'admin_ingresos_page')
		self.assertContains(respuesta, 'data-open-payment-history')
		self.assertContains(respuesta, '#payment-history')
		self.assertContains(respuesta, 'Historial de amortizaciones')
		self.assertContains(respuesta, 'id="modal-historial-amortizaciones"')
		self.assertContains(respuesta, 'Abono recibido en ventanilla')
		self.assertContains(respuesta, 'Número de recibo:</strong> REC-ING-01')
		contenido = respuesta.content.decode()
		self.assertLess(contenido.index('>Amortizar</button>'), contenido.index('class="income-history-button"'))

	def test_cuentas_y_consolidado_ordenan_por_nit_y_muestran_el_nit(self):
		cobros = [self.cobro]
		for digito in (9, 0, 2):
			cliente = Cliente.objects.create(
				nombre=f'Cliente con NIT terminado en {digito}',
				nit=f'12345678-{digito}',
			)
			cobros.append(CobroHonorario.objects.create(
				cliente=cliente,
				periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
				anio=2026,
				periodo_numero=digito + 1,
				concepto=f'Honorarios NIT {digito}',
				monto_total=Decimal('100.00'),
			))
		cobros_ordenados = sorted(cobros, key=lambda cobro: int(cobro.cliente.nit[-1]))
		clientes_ordenados = [cobro.cliente_id for cobro in cobros_ordenados]

		cuentas = self.client.get(reverse('ingresos:index'), {'anio': 2026})

		self.assertEqual(
			[cobro.pk for cobro in cuentas.context['cobros']],
			[cobro.pk for cobro in cobros_ordenados],
		)
		for cobro in cobros:
			self.assertContains(cuentas, f'NIT: {cobro.cliente.nit}')

		consolidado = self.client.get(reverse('ingresos:index'), {'anio': 2026, 'vista': 'clientes'})

		self.assertEqual(
			[grupo['cliente'].pk for grupo in consolidado.context['clientes_consolidados']],
			clientes_ordenados,
		)
		for cobro in cobros:
			self.assertContains(consolidado, f'NIT: {cobro.cliente.nit}')

	def test_muestra_el_icono_deshabilitado_si_el_cobro_no_tiene_pagos(self):
		cliente_sin_pagos = Cliente.objects.create(nombre='Empresa sin pagos', nit='ING-002')
		CobroHonorario.objects.create(
			cliente=cliente_sin_pagos,
			periodo_tipo=CobroHonorario.Periodicidad.MENSUAL,
			anio=2026,
			periodo_numero=10,
			concepto='Honorarios octubre',
			monto_base=Decimal('300.00'),
			monto_total=Decimal('300.00'),
			fecha_vencimiento=date(2026, 10, 28),
		)

		respuesta = self.client.get(reverse('ingresos:index'), {'anio': 2026})

		self.assertEqual(respuesta.status_code, 200)
		contenido = respuesta.content.decode()
		self.assertEqual(contenido.count('class="income-history-button"'), 2)
		self.assertRegex(contenido, r'<button(?=[^>]*class="income-history-button")(?=[^>]*disabled)[^>]*>')

	def test_registra_un_recibo_consolidado_y_distribuye_abonos_por_cuenta(self):
		extraordinario = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
			tipo_ingreso=CobroHonorario.TipoIngreso.EXTRAORDINARIO,
			anio=2026,
			periodo_numero=12,
			concepto='Certificado extraordinario',
			monto_base=Decimal('50.00'),
			monto_total=Decimal('50.00'),
			fecha_vencimiento=date(2026, 12, 31),
		)
		trimestral = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.TRIMESTRAL,
			anio=2026,
			periodo_numero=4,
			concepto='Honorarios trimestrales',
			monto_base=Decimal('300.00'),
			monto_total=Decimal('300.00'),
		)
		cobro_anterior = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.ANUAL,
			anio=2025,
			periodo_numero=0,
			concepto='Honorarios anuales anteriores',
			monto_base=Decimal('75.00'),
			monto_total=Decimal('75.00'),
		)

		respuesta = self.client.post(
			reverse('ingresos:cobrar_cliente', args=[self.cliente.pk]),
			{
				'cobro_ids': [str(self.cobro.pk), str(extraordinario.pk), str(trimestral.pk)],
				f'monto_{self.cobro.pk}': '200.00',
				f'monto_{extraordinario.pk}': '25.00',
				f'monto_{trimestral.pk}': '100.00',
				'numero_recibo': 'REC-MULTI-01',
				'fecha_pago': '2026-12-18',
				'metodo_pago': PagoHonorario.MetodoPago.EFECTIVO,
				'observaciones': 'Pago de varias cuentas',
			},
		)

		recibo = ReciboIngreso.objects.get(numero_recibo='REC-MULTI-01')
		self.assertRedirects(respuesta, '/ingresos/?vista=clientes', fetch_redirect_response=False)
		self.assertEqual(recibo.monto_total, Decimal('325.00'))
		self.assertEqual(recibo.aplicaciones.count(), 3)
		self.cobro.refresh_from_db()
		extraordinario.refresh_from_db()
		trimestral.refresh_from_db()
		self.assertEqual(self.cobro.estado, CobroHonorario.Estado.PAGADO)
		self.assertEqual(self.cobro.saldo_pendiente, Decimal('0.00'))
		self.assertEqual(extraordinario.saldo_pendiente, Decimal('25.00'))
		self.assertEqual(trimestral.saldo_pendiente, Decimal('200.00'))
		self.assertEqual(cobro_anterior.saldo_pendiente, Decimal('75.00'))

		resumen = self.client.get(reverse('ingresos:index'), {'anio': 2026, 'vista': 'clientes'})
		self.assertEqual(resumen.context['total_recibos'], 1)
		self.assertEqual(resumen.context['total_ingresos_anio'], Decimal('425.00'))
		self.assertEqual(resumen.context['total_operaciones_ingreso'], 2)
		self.assertEqual(len(resumen.context['clientes_consolidados']), 1)
		self.assertEqual(resumen.context['clientes_consolidados'][0]['cantidad_cobros'], 3)
		self.assertEqual(
			resumen.context['clientes_consolidados'][0]['saldo_pendiente'],
			Decimal('300.00'),
		)
		self.assertContains(resumen, 'REC-MULTI-01')
		historiales = self.client.get(reverse('ingresos:index'), {'anio': 2026, 'vista': 'cuentas'})
		self.assertEqual(
			historiales.content.decode().count('Número de recibo:</strong> REC-MULTI-01'),
			3,
		)

	def test_pestana_por_cliente_muestra_el_modal_consolidado_y_sus_assets(self):
		respuesta = self.client.get(reverse('ingresos:index'), {'vista': 'clientes'})

		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'data-open-consolidated-modal')
		self.assertContains(respuesta, 'id="modal-cobro-consolidado-')
		self.assertContains(respuesta, 'Honorarios octubre')
		self.assertContains(respuesta, 'name="numero_recibo"')
		self.assertContains(respuesta, 'data-allocation-total')
		self.assertContains(respuesta, 'css/ingresos/modals/cobrar_consolidado')
		self.assertContains(respuesta, 'js/ingresos/modals/cobrar_consolidado')

	def test_cobro_consolidado_rechaza_abono_superior_al_saldo_sin_guardar_recibo(self):
		respuesta = self.client.post(
			reverse('ingresos:cobrar_cliente', args=[self.cliente.pk]),
			{
				'cobro_ids': [str(self.cobro.pk)],
				f'monto_{self.cobro.pk}': '200.01',
				'numero_recibo': 'REC-EXCESO',
				'fecha_pago': '2026-12-18',
				'metodo_pago': PagoHonorario.MetodoPago.EFECTIVO,
			},
			follow=True,
		)

		self.assertEqual(respuesta.status_code, 200)
		self.assertContains(respuesta, 'no puede superar su saldo')
		self.assertFalse(ReciboIngreso.objects.filter(numero_recibo='REC-EXCESO').exists())
		self.assertEqual(self.cobro.pagos.count(), 1)

	def test_carga_assets_homonimos_y_modales(self):
		respuesta = self.client.get(reverse('ingresos:index'))
		contenido = respuesta.content.decode()
		self.assertRegex(contenido, r'/static/css/ingresos/ingresos\.[a-f0-9]+\.css')
		self.assertRegex(contenido, r'/static/js/ingresos/ingresos\.[a-f0-9]+\.js')
		self.assertRegex(contenido, r'/static/css/ingresos/modals/registrar_pago\.[a-f0-9]+\.css')
		self.assertRegex(contenido, r'/static/js/ingresos/modals/registrar_pago\.[a-f0-9]+\.js')
		self.assertContains(respuesta, 'id="modal-registrar-pago"')
		self.assertNotContains(respuesta, 'modal-cobro-extra')
		self.assertNotContains(respuesta, 'Crear cobro extra')