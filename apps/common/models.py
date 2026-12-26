from django.db import models


class ReleaseData(models.Model):
    """Which release last loaded its facts into this database (ADR-053). One row at most."""

    ONLY_ROW = 1

    id = models.PositiveSmallIntegerField(primary_key=True, default=ONLY_ROW, editable=False)
    revision = models.CharField(max_length=40)
    loaded_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name_plural = "release data"

    def __str__(self) -> str:
        return self.revision
