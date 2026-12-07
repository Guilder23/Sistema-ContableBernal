from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.utils import timezone

from apps.clientes.permissions import puede_gestionar_clientes


@login_required
def index(request):
	return render(request, 'dashboard/dashboard.html', {
		'fecha_actual': timezone.localdate(),
		'puede_gestionar': puede_gestionar_clientes(request.user),
	})
