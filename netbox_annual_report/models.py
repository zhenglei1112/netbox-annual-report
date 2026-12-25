from django.conf import settings
from django.db import models
from django.utils import timezone


class Edition(models.Model):
    year = models.PositiveSmallIntegerField(unique=True)
    theme = models.CharField(max_length=40, default="微光成网")
    excluded = models.ManyToManyField(settings.AUTH_USER_MODEL, blank=True, related_name="+")
    active = models.ForeignKey("Batch", null=True, on_delete=models.PROTECT, related_name="+")
    sealed = models.DateTimeField(null=True)
    problem = models.CharField(max_length=180, blank=True)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        default_permissions = ()
        permissions = [("manage_edition", "管理年度报告")]

    def __str__(self):
        return str(self.year)


class Batch(models.Model):
    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="batches")
    slot = models.CharField(max_length=32)
    created = models.DateTimeField(default=timezone.now)
    finished = models.DateTimeField(null=True)
    state = models.CharField(max_length=18, default="running")
    summary = models.JSONField(default=dict)
    total = models.PositiveIntegerField(default=0)
    done = models.PositiveIntegerField(default=0)
    note = models.CharField(max_length=180, blank=True)
    operator = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )

    class Meta:
        default_permissions = ()
        ordering = ["-pk"]


class Snapshot(models.Model):
    batch = models.ForeignKey(Batch, on_delete=models.CASCADE, related_name="copies")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    data = models.JSONField(default=dict)

    class Meta:
        default_permissions = ()
        unique_together = (("batch", "owner"),)


class Reading(models.Model):
    edition = models.ForeignKey(Edition, on_delete=models.CASCADE, related_name="reading")
    owner = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    invited = models.BooleanField(default=False)
    opened = models.BooleanField(default=False)
    chapter = models.CharField(max_length=40, blank=True)
    completed = models.BooleanField(default=False)

    class Meta:
        default_permissions = ()
        unique_together = (("edition", "owner"),)
