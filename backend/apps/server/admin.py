from django.contrib import admin

from .models import ServerAccess, ServerAction


@admin.register(ServerAccess)
class ServerAccessAdmin(admin.ModelAdmin):
    list_display = ('user', 'granted_by', 'created_at')
    raw_id_fields = ('user', 'granted_by')


@admin.register(ServerAction)
class ServerActionAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'unit', 'operation', 'succeeded')
    list_filter = ('operation', 'succeeded')
