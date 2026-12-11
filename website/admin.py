from django.contrib import admin

from .models import (
    ActivityEvent,
    Product,
    ProductCategory,
    ProjectImage,
    ProjectItem,
    QuoteEnquiry,
    SiteSetting,
)


class ProjectImageInline(admin.TabularInline):
    model = ProjectImage
    extra = 1


@admin.register(ProductCategory)
class ProductCategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'chip_label', 'display_order', 'is_active')
    list_editable = ('display_order', 'is_active')
    prepopulated_fields = {'slug': ('name',)}


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ('name', 'brand', 'category', 'sub_category', 'is_visible', 'display_order')
    list_filter = ('category', 'brand', 'is_visible')
    list_editable = ('is_visible', 'display_order')
    search_fields = ('name', 'brand', 'description')


@admin.register(ProjectItem)
class ProjectItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'category', 'location', 'is_visible', 'display_order')
    list_filter = ('category', 'is_visible')
    list_editable = ('is_visible', 'display_order')
    inlines = [ProjectImageInline]


@admin.register(QuoteEnquiry)
class QuoteEnquiryAdmin(admin.ModelAdmin):
    list_display = ('full_name', 'mobile_number', 'project_type', 'product_interested', 'status', 'created_at')
    list_filter = ('status', 'project_type')
    search_fields = ('full_name', 'company_name', 'mobile_number', 'email_address', 'message')


@admin.register(SiteSetting)
class SiteSettingAdmin(admin.ModelAdmin):
    list_display = ('company_name', 'proprietor_name', 'primary_phone', 'whatsapp_number', 'email')


@admin.register(ActivityEvent)
class ActivityEventAdmin(admin.ModelAdmin):
    list_display = ('event_type', 'detail', 'device', 'source', 'created_at')
    list_filter = ('event_type', 'device')
