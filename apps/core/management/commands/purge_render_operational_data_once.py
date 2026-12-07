from django.conf import settings
from django.contrib.admin.models import LogEntry
from django.contrib.sessions.models import Session
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.agenda.models import EventoAgenda, GoogleCalendarCredential
from apps.core.models import OneTimeDeploymentAction
from apps.credenciales.models import Credencial
from apps.deudas_anteriores.models import AbonoDeudaAnterior, CobroAnterior
from apps.gastos.models import RegistroFinanciero
from apps.historial.models import EntradaHistorial
from apps.honorarios.models import CobroHonorario, TarifaCliente
from apps.notificaciones.models import Notificacion
from apps.obligaciones.models import ConfiguracionCliente, DiaNoLaborable, Obligacion
from apps.requerimientos.models import Requerimiento
from apps.servicios.models import ClienteOcasional, PagoServicioTramite, ServicioTramite
from apps.tareas.models import Tarea


ACTION_NAME = 'purge_render_operational_data_preserve_clients_and_types_v2'
MODELS_TO_CLEAR = (
	# Delete protected payments and dependent records before their parents.
	PagoServicioTramite,
	ServicioTramite,
	ClienteOcasional,
	AbonoDeudaAnterior,
	CobroAnterior,
	Tarea,
	ConfiguracionCliente,
	DiaNoLaborable,
	TarifaCliente,
	CobroHonorario,
	EntradaHistorial,
	Obligacion,
	RegistroFinanciero,
	Credencial,
	Requerimiento,
	EventoAgenda,
	GoogleCalendarCredential,
	Notificacion,
	LogEntry,
	Session,
)


class Command(BaseCommand):
	help = (
		'En Render, elimina una sola vez los datos operativos, conservando clientes, '
		'tipos de obligaciones y cuentas de usuario.'
	)

	def handle(self, *args, **options):
		if not settings.RENDER_PURGE_CLIENT_DATA_ONCE:
			self.stdout.write('Limpieza omitida: RENDER_PURGE_CLIENT_DATA_ONCE no está habilitado.')
			return

		with transaction.atomic():
			_, created = OneTimeDeploymentAction.objects.get_or_create(name=ACTION_NAME)
			if not created:
				self.stdout.write('Limpieza omitida: ya se ejecutó en esta base de datos.')
				return

			deleted_total = 0
			for model in MODELS_TO_CLEAR:
				deleted, _ = model.objects.all().delete()
				deleted_total += deleted

		self.stdout.write(
			self.style.SUCCESS(
				f'Limpieza completada una sola vez. Registros eliminados: {deleted_total}. '
				'Se conservaron clientes, tipos de obligaciones y usuarios.'
			)
		)
