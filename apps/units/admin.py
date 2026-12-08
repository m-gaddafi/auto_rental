from django.contrib import admin

from .models import Property, Unit, UnitStatusPeriod


@admin.register(Property)
class PropertyAdmin(admin.ModelAdmin):
    list_display = ('name', 'is_active')
    search_fields = ('name',)
    list_filter = ('is_active',)


@admin.register(Unit)
class UnitAdmin(admin.ModelAdmin):
    list_display = ('property', 'unit_id', 'tenant_name', 'tenant_phone', 'monthly_rate', 'is_active')
    search_fields = ('unit_id', 'tenant_name', 'tenant_phone', 'property__name')
    list_filter = ('is_active',)

    def has_add_permission(self, request):
        return request.user.is_superuser or request.user.is_staff

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.is_staff

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser or request.user.is_staff


@admin.register(UnitStatusPeriod)
class UnitStatusPeriodAdmin(admin.ModelAdmin):
    list_display = ('unit', 'status', 'start_month', 'end_month')
    list_filter = ('status', 'start_month')
    search_fields = ('unit__unit_id', 'unit__tenant_name')
