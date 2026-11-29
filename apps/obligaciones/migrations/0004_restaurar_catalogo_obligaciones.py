from django.db import migrations


def restaurar_catalogo(apps, schema_editor):
    TipoObligacion = apps.get_model('obligaciones', 'TipoObligacion')
    registros = (
        ('rcv', 'RCV', 'mensual', 'dia_fijo', 9),
        ('iva_200', 'IVA 200', 'mensual', 'digito_nit', None),
        ('it_400', 'IT 400', 'mensual', 'digito_nit', None),
        ('gestora', 'Gestora', 'mensual', 'ultimo_habil', None),
        ('ministerio', 'Ministerio', 'mensual', 'dia_fijo', 15),
        ('rc_iva_610', 'RC-IVA 610', 'trimestral', 'manual', None),
        ('anexo_110', 'Anexo 110', 'trimestral', 'manual', None),
        ('estados_financieros', 'Estados financieros', 'anual', 'cierre_fiscal_120', None),
        ('iue_500', 'IUE 500', 'anual', 'cierre_fiscal_120', None),
        ('formulario_605', 'Formulario 605', 'anual', 'cierre_fiscal_120', None),
        ('bancarizacion', 'Bancarización', 'mensual', 'ultimo_habil', None),
        ('formulario_608', 'Formulario 608', 'mensual', 'ultimo_habil', None),
        ('informacion_hotelera', 'Información hotelera (Hoteles)', 'bimensual', 'ultimo_habil', None),
        ('informacion_construccion', 'Envío de información de construcción', 'semestral', 'ultimo_habil', None),
    )
    for codigo, nombre, periodicidad, regla, dia in registros:
        TipoObligacion.objects.using(schema_editor.connection.alias).get_or_create(
            codigo=codigo,
            defaults={
                'nombre': nombre,
                'periodicidad': periodicidad,
                'regla_vencimiento': regla,
                'dia_vencimiento': dia,
                'meses_despues_periodo': 1,
                'activa': True,
            },
        )


class Migration(migrations.Migration):
    dependencies = [('obligaciones', '0003_periodicidades_y_catalogo_ampliado')]

    operations = [
        migrations.RunPython(restaurar_catalogo, migrations.RunPython.noop),
    ]
