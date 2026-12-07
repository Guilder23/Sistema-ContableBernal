from django.db import models


class OneTimeDeploymentAction(models.Model):
	name = models.CharField(max_length=100, unique=True)
	completed_at = models.DateTimeField(auto_now_add=True)

	class Meta:
		verbose_name = 'acción única de despliegue'
		verbose_name_plural = 'acciones únicas de despliegue'

	def __str__(self):
		return self.name
