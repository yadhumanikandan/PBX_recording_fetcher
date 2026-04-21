from django.contrib import admin
from .models import UserProfile, ExtensionName


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ('user', 'allowed_extensions')
    search_fields = ('user__username',)


@admin.register(ExtensionName)
class ExtensionNameAdmin(admin.ModelAdmin):
    list_display = ('extension', 'name')
    list_editable = ('name',)
    search_fields = ('extension', 'name')
    ordering = ('extension',)
