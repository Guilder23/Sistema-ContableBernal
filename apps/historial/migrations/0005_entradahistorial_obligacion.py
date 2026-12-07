import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

	dependencies = [
		('historial', '0004_alter_entradahistorial_seccion'),
		('obligaciones', '0005_asociar_obligaciones_a_cobros'),
	]

	operations = [
		migrations.AddField(
			model_name='entradahistorial',
			name='obligacion',
			field=models.ForeignKey(
				blank=True,
				null=True,
				on_delete=django.db.models.deletion.SET_NULL,
				related_name='entradas_historial',
				to='obligaciones.obligacion',
			),
		),
	]
