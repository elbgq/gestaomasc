"""
URL configuration for gestaomasc project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/6.0/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

# gestaomasc/urls.py

from django.contrib import admin
from django.urls import path, include
from django.contrib.auth.decorators import login_required
from django.contrib.auth import views as auth_views
from core.views import home


urlpatterns = [
    # Site protegido por login
    path('', home, name='home'),
    # redirect_authenticated_user: quem já entrou e abre o login de novo vai direto para o início
    path('login/', auth_views.LoginView.as_view(template_name='registration/login.html', redirect_authenticated_user=True), name='login'),
    path('logout/', auth_views.LogoutView.as_view(next_page='login'), name='logout'),

    path('cadastros/', include('cadastros.urls', namespace='cadastros')),
    path('comercial/', include('comercial.urls', namespace='comercial')),
    path('financeiro/', include('financeiro.urls', namespace='financeiro')),
    path('relatorios/', include('relatorios.urls', namespace='relatorios')),
    path('contabil/', include('contabil.urls', namespace='contabil')),

    path('admin/', admin.site.urls),
]

