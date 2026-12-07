from datetime import date
from decimal import Decimal
import os
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase

from apps.credenciales.permissions import CREDENCIALES_REAUTH_SESSION_KEY
from apps.clientes.models import Cliente
from apps.core.models import OneTimeDeploymentAction
from apps.honorarios.models import CobroHonorario, PagoHonorario, TarifaCliente
from apps.obligaciones.models import Obligacion, TipoObligacion
from apps.servicios.models import ClienteOcasional, PagoServicioTramite, ServicioTramite
from apps.tareas.models import Tarea


class ModulePageTests(TestCase):
	pages = [
		('/dashboard/', 'dashboard', 'dashboard'),
		('/usuarios/', 'usuarios', 'usuarios'),
		('/clientes/', 'clientes', 'clientes'),
		('/credenciales/', 'credenciales', 'credenciales'),
		('/obligaciones/', 'obligaciones', 'obligaciones'),
		('/tareas/', 'tareas', 'tareas'),
		('/honorarios/', 'honorarios', 'honorarios'),
		('/ingresos/', 'ingresos', 'ingresos'),
		('/gastos/', 'gastos', 'gastos'),
		('/servicios/', 'servicios', 'servicios'),
		('/requerimientos/', 'requerimientos', 'requerimientos'),
		('/agenda/', 'agenda', 'agenda'),
		('/documentos/', 'documentos', 'documentos'),
		('/historial/', 'historial', 'historial'),
		('/notificaciones/', 'notificaciones', 'notificaciones'),
		('/reportes/', 'reportes', 'reportes'),
		('/configuracion/', 'configuracion', 'configuracion'),
	]

	def setUp(self):
		user_model = get_user_model()
		self.user = user_model.objects.create_user(username='auxiliar', password='ClaveLocal123!')
		self.admin = user_model.objects.create_superuser(username='administrador', password='ClaveLocal123!')

	def test_login_is_manual_html_and_authenticates(self):
		response = self.client.get('/usuarios/login/')
		self.assertEqual(response.status_code, 200)
		self.assertContains(response, 'name="username"')
		self.assertContains(response, 'name="password"')
		self.assertContains(response, 'css/usuarios/login.css')
		self.assertContains(response, 'js/usuarios/login.js')

		response = self.client.post(
			'/usuarios/login/',
			{'username': 'auxiliar', 'password': 'ClaveLocal123!'},
		)
		self.assertRedirects(response, '/dashboard/')

	def test_module_pages_require_authentication(self):
		response = self.client.get('/clientes/')
		self.assertRedirects(response, '/usuarios/login/?next=/clientes/')

	def test_each_module_renders_its_own_css_and_javascript(self):
		self.client.force_login(self.admin)
		for path, asset_folder, asset_name in self.pages:
			with self.subTest(path=path):
				if path == '/credenciales/':
					session = self.client.session
					session[CREDENCIALES_REAUTH_SESSION_KEY] = True
					session.save()
				response = self.client.get(path)
				self.assertEqual(response.status_code, 200)
				self.assertContains(response, f'css/{asset_folder}/{asset_name}.css')
				self.assertContains(response, f'js/{asset_folder}/{asset_name}.js')


class InitialDatabaseCleanupTests(TestCase):
	def setUp(self):
		self.cliente = Cliente.objects.create(nombre='Cliente preservado', nit='CLEAN-001')
		self.tipo = TipoObligacion.objects.create(
			codigo='tipo_preservado',
			nombre='Tipo preservado',
			periodicidad=TipoObligacion.Periodicidad.MENSUAL,
		)
		self.obligacion = Obligacion.objects.create(
			cliente=self.cliente,
			tipo=self.tipo,
			anio=2026,
			periodo_numero=12,
			periodo_inicio=date(2026, 12, 1),
			periodo_fin=date(2026, 12, 31),
		)
		Tarea.objects.create(obligacion=self.obligacion)
		TarifaCliente.objects.create(cliente=self.cliente, monto_mensual_sin_movimiento=Decimal('250.00'))
		self.cobro = CobroHonorario.objects.create(
			cliente=self.cliente,
			periodo_tipo=CobroHonorario.Periodicidad.EXTRA,
			anio=2026,
			concepto='Cobro que debe eliminarse',
			monto_total=Decimal('100.00'),
		)
		PagoHonorario.objects.create(
			cobro=self.cobro,
			monto=Decimal('50.00'),
			fecha_pago=date(2026, 12, 7),
		)
		cliente_ocasional = ClienteOcasional.objects.create(nombre='Cliente ocasional')
		servicio = ServicioTramite.objects.create(
			cliente=cliente_ocasional,
			concepto='Trámite',
			monto_total=Decimal('80.00'),
		)
		PagoServicioTramite.objects.create(
			servicio=servicio,
			monto=Decimal('20.00'),
			fecha_pago=date(2026, 12, 7),
		)

	def test_no_elimina_datos_fuera_de_render(self):
		with patch.dict(os.environ, {'RENDER_EXTERNAL_HOSTNAME': ''}):
			call_command('limpiar_datos_iniciales')

		self.assertTrue(Cliente.objects.filter(pk=self.cliente.pk).exists())
		self.assertTrue(Obligacion.objects.filter(pk=self.obligacion.pk).exists())
		self.assertTrue(CobroHonorario.objects.filter(pk=self.cobro.pk).exists())
		self.assertFalse(OneTimeDeploymentAction.objects.exists())

	def test_ejecuta_una_vez_en_render_y_preserva_clientes_y_tipos(self):
		with patch.dict(os.environ, {'RENDER_EXTERNAL_HOSTNAME': 'sistema.onrender.com'}):
			call_command('limpiar_datos_iniciales')

			self.assertTrue(Cliente.objects.filter(pk=self.cliente.pk).exists())
			self.assertTrue(TipoObligacion.objects.filter(pk=self.tipo.pk).exists())
			self.assertFalse(Obligacion.objects.exists())
			self.assertFalse(Tarea.objects.exists())
			self.assertFalse(TarifaCliente.objects.exists())
			self.assertFalse(CobroHonorario.objects.exists())
			self.assertFalse(PagoHonorario.objects.exists())
			self.assertFalse(ClienteOcasional.objects.exists())
			self.assertFalse(ServicioTramite.objects.exists())
			self.assertFalse(PagoServicioTramite.objects.exists())
			self.assertEqual(OneTimeDeploymentAction.objects.count(), 1)

			nueva_obligacion = Obligacion.objects.create(
				cliente=self.cliente,
				tipo=self.tipo,
				anio=2027,
				periodo_numero=1,
				periodo_inicio=date(2027, 1, 1),
				periodo_fin=date(2027, 1, 31),
			)
			call_command('limpiar_datos_iniciales')

		self.assertTrue(Obligacion.objects.filter(pk=nueva_obligacion.pk).exists())
