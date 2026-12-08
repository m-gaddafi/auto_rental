from decimal import Decimal
from builtins import property as builtin_property

from django.db import models
from django.db.models import Q


class Property(models.Model):
    name = models.CharField(max_length=150, unique=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['name']

    def __str__(self):
        return self.name


class Unit(models.Model):
    property = models.ForeignKey(Property, null=True, blank=True, on_delete=models.CASCADE, related_name='units')
    unit_id = models.CharField(max_length=50, unique=True)
    tenant_name = models.CharField(max_length=255, blank=True)
    tenant_phone = models.CharField(max_length=30, blank=True)
    monthly_rate = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    is_active = models.BooleanField(default=True)
    is_occupied = models.BooleanField(default=False)

    def save(self, *args, **kwargs):
        # Vacancy controls whether the unit is active in the rental system.
        self.is_active = self.is_occupied
        update_fields = kwargs.get('update_fields')
        if update_fields is not None and 'is_occupied' in update_fields:
            kwargs['update_fields'] = set(update_fields) | {'is_active'}
        super().save(*args, **kwargs)

    def __str__(self):
        return self.unit_id

    @builtin_property
    def total_paid(self):
        from apps.masterlog.models import MasterLogEntry

        total = MasterLogEntry.objects.filter(unit=self, status='confirmed').aggregate(total=models.Sum('amount_paid'))['total'] or Decimal('0')
        return Decimal(total)

    @builtin_property
    def current_balance(self):
        return self.monthly_rate - self.total_paid


class UnitStatusPeriod(models.Model):
    STATUS_CHOICES = [
        ('vacant', 'Vacant'),
        ('left_unpaid', 'Left without paying'),
    ]

    unit = models.ForeignKey(Unit, on_delete=models.CASCADE, related_name='status_periods')
    status = models.CharField(max_length=20, choices=STATUS_CHOICES)
    start_month = models.DateField()
    end_month = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ['unit_id', 'start_month']
        constraints = [
            models.CheckConstraint(
                condition=Q(end_month__isnull=True) | Q(end_month__gte=models.F('start_month')),
                name='unit_status_period_end_after_start',
            ),
        ]
        indexes = [
            models.Index(fields=['unit', 'status', 'start_month']),
        ]

    def clean(self):
        from django.core.exceptions import ValidationError

        if self.start_month and self.start_month.day != 1:
            raise ValidationError({'start_month': 'Status periods must start on the first day of a month.'})
        if self.end_month and self.end_month.day != 1:
            raise ValidationError({'end_month': 'Status periods must end on the first day of a month.'})
        if self.status == 'left_unpaid' and self.end_month != self.start_month:
            raise ValidationError({'end_month': 'An unpaid departure applies to exactly one month.'})

    def __str__(self):
        return f'{self.unit.unit_id} - {self.status} ({self.start_month:%Y-%m})'
