from django.urls import path

from . import views

urlpatterns = [
    path('', views.home, name='home'),

    # Admin Portal Pages
    path('manage/', views.admin_dashboard, name='admin_dashboard'),
    path('manage/gallery/', views.admin_gallery, name='admin_gallery'),
    path('manage/login/', views.admin_login, name='admin_login'),
    path('manage/logout/', views.admin_logout, name='admin_logout'),
    path('manage/quotes/', views.admin_quotes, name='admin_quotes'),
    path('manage/settings/', views.admin_settings, name='admin_settings'),

    # Product Categories API
    path('api/manage/categories/', views.api_categories_list, name='api_categories_list'),
    path('api/manage/categories/save/', views.api_category_save, name='api_category_save'),
    path('api/manage/categories/<int:pk>/toggle/', views.api_category_toggle, name='api_category_toggle'),
    path('api/manage/categories/<int:pk>/move/', views.api_category_move, name='api_category_move'),
    path('api/manage/categories/<int:pk>/delete/', views.api_category_delete, name='api_category_delete'),

    # Product Catalog API
    path('api/manage/products/', views.api_products_list, name='api_products_list'),
    path('api/manage/products/save/', views.api_product_save, name='api_product_save'),
    path('api/manage/products/<int:pk>/toggle/', views.api_product_toggle, name='api_product_toggle'),
    path('api/manage/products/<int:pk>/move/', views.api_product_move, name='api_product_move'),
    path('api/manage/products/<int:pk>/delete/', views.api_product_delete, name='api_product_delete'),

    # Projects Gallery API
    path('api/manage/projects/', views.api_projects_list, name='api_projects_list'),
    path('api/manage/projects/save/', views.api_project_save, name='api_project_save'),
    path('api/manage/projects/<int:pk>/toggle/', views.api_project_toggle, name='api_project_toggle'),
    path('api/manage/projects/<int:pk>/move/', views.api_project_move, name='api_project_move'),
    path('api/manage/projects/<int:pk>/delete/', views.api_project_delete, name='api_project_delete'),

    # Quote Enquiries API
    path('api/enquiries/submit/', views.api_enquiry_submit, name='api_enquiry_submit'),
    path('api/manage/enquiries/<int:pk>/status/', views.api_enquiry_status, name='api_enquiry_status'),
    path('api/manage/enquiries/<int:pk>/delete/', views.api_enquiry_delete, name='api_enquiry_delete'),

    # Settings, Staff & Telemetry API
    path('api/manage/settings/save/', views.api_settings_save, name='api_settings_save'),
    path('api/manage/staff/add/', views.api_staff_add, name='api_staff_add'),
    path('api/manage/staff/<int:pk>/remove/', views.api_staff_remove, name='api_staff_remove'),
    path('api/manage/seed-defaults/', views.api_seed_defaults, name='api_seed_defaults'),
    path('api/track/', views.api_track_event, name='api_track_event'),
]
