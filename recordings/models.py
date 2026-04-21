from django.db import models
from django.contrib.auth.models import User
from django.db.models.signals import post_save
from django.dispatch import receiver


class UserProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='profile')
    allowed_extensions = models.TextField(
        blank=True,
        default='',
        help_text='Comma-separated extension numbers this user can view. Empty = no access.',
    )

    def __str__(self):
        return f'Profile({self.user.username})'

    def get_allowed_extensions(self):
        """Return a set of allowed extension strings, or None for superusers (unrestricted)."""
        if self.user.is_superuser:
            return None
        raw = self.allowed_extensions.strip()
        if not raw:
            return set()
        return {e.strip() for e in raw.split(',') if e.strip()}

    def can_view_extension(self, extension):
        allowed = self.get_allowed_extensions()
        return allowed is None or extension in allowed


@receiver(post_save, sender=User)
def create_user_profile(sender, instance, created, **kwargs):
    if created:
        UserProfile.objects.get_or_create(user=instance)


class ExtensionName(models.Model):
    extension = models.CharField(
        max_length=20,
        unique=True,
        help_text='Extension number (e.g. 5011)',
    )
    name = models.CharField(
        max_length=100,
        help_text='Real name to display instead of the extension number',
    )

    class Meta:
        ordering = ['extension']
        verbose_name = 'Extension Name'
        verbose_name_plural = 'Extension Names'

    def __str__(self):
        return f'{self.extension} — {self.name}'
