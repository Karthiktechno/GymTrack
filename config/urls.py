"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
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
from django.contrib import admin
from django.urls import path
from django.contrib.auth import views as auth_views
from accounts import views

urlpatterns = [
    path('admin/', admin.site.urls),
    path('', views.home, name='home'),
    path('register/gym/', views.gym_register, name='gym_register'),
    path('register/gym/verify/', views.gym_verify, name='gym_verify'),
    path('login/', views.gym_login, name='login'),
    path('logout/', views.logout_view, name='logout'),
    path('password/forgot/', views.forgot_password, name='forgot_password'),
    path('password/forgot/verify/', views.password_reset_verify, name='password_reset_verify'),
    path('dashboard/', views.dashboard, name='dashboard'),
    path('platform/', views.platform_dashboard, name='platform_dashboard'),
    path('platform/gym/<str:gym_id>/<str:status>/', views.update_gym_status, name='update_gym_status'),
    path('coach/', views.coach_dashboard, name='coach_dashboard'),
    path('coach/members/add/', views.add_member, name='add_member'),
    path('coach/members/<str:member_id>/', views.member_action, name='member_action'),
    path('coach/memberships/<int:membership_id>/payment/', views.record_payment, name='record_payment'),
    path('activate/member/', views.member_activate, name='member_activate'),
    path('activate/member/verify/', views.member_activation_verify, name='member_activation_verify'),
    path('member/', views.member_dashboard, name='member_dashboard'),
    path('password/change/', auth_views.PasswordChangeView.as_view(template_name='password_change.html'), name='password_change'),
]
