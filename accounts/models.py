from django.contrib.auth.models import AbstractUser
from django.db import models

from core.models import TimeStampedModel

from .managers import UserManager


class User(TimeStampedModel, AbstractUser):
    username = None
    email = models.EmailField(
        unique=True,
        error_messages={"unique": "A user with that email already exists."},
    )
    # The registration form requires a phone. Not unique, because families share numbers.
    phone = models.CharField(max_length=15, blank=True, default="", db_index=True)
    email_verified_at = models.DateTimeField(null=True, blank=True)
    anonymised_at = models.DateTimeField(null=True, blank=True)

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = UserManager()

    class Meta:
        verbose_name = "user"
        verbose_name_plural = "users"

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        self.email = UserManager.normalize_email(self.email)
        super().save(*args, **kwargs)
