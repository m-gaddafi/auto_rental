from datetime import date, datetime

from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils.timezone import localdate
from rest_framework import viewsets
from rest_framework.decorators import action, api_view, permission_classes
from rest_framework.exceptions import ValidationError
from accounts.permissions import IsManagerOrAdmin
from rest_framework.response import Response

from apps.masterlog.services import LEDGER_STATUSES, build_rent_sheet
from .models import Property, Unit, UnitStatusPeriod
from .serializers import PropertySerializer, UnitSerializer


def _parse_month(value, field_name='month'):
    try:
        parsed = datetime.strptime(value, '%Y-%m').date()
    except (TypeError, ValueError):
        raise ValidationError({field_name: 'Use YYYY-MM format.'})
    return parsed.replace(day=1)


def _next_month(month):
    if month.month == 12:
        return date(month.year + 1, 1, 1)
    return date(month.year, month.month + 1, 1)


def _previous_month(month):
    if month.month == 1:
        return date(month.year - 1, 12, 1)
    return date(month.year, month.month - 1, 1)


@transaction.atomic
def _set_unit_vacant(unit, start_month):
    if start_month > localdate().replace(day=1):
        raise ValidationError({'start_month': 'Vacancy cannot start in a future month.'})
    open_period = UnitStatusPeriod.objects.filter(
        unit=unit,
        status='vacant',
        end_month__isnull=True,
    ).first()
    if open_period:
        if open_period.start_month != start_month:
            raise ValidationError({'start_month': 'This unit already has an open vacancy period.'})
    else:
        overlapping = UnitStatusPeriod.objects.filter(
            unit=unit,
            status='vacant',
            start_month__lte=start_month,
        ).filter(Q(end_month__isnull=True) | Q(end_month__gte=start_month)).exists()
        if overlapping:
            raise ValidationError({'start_month': 'This month is already within a vacancy period.'})
        UnitStatusPeriod.objects.create(
            unit=unit,
            status='vacant',
            start_month=start_month,
        )
    unit.is_occupied = False
    unit.save(update_fields=['is_occupied'])


@transaction.atomic
def _set_unit_occupied(unit, occupied_from):
    if occupied_from > localdate().replace(day=1):
        raise ValidationError({'occupied_from': 'Occupancy cannot start in a future month.'})
    for period in UnitStatusPeriod.objects.filter(
        unit=unit,
        status='vacant',
        end_month__isnull=True,
    ):
        if period.start_month >= occupied_from:
            period.delete()
        else:
            period.end_month = _previous_month(occupied_from)
            period.save(update_fields=['end_month'])
    unit.is_occupied = True
    unit.save(update_fields=['is_occupied'])


class PropertyViewSet(viewsets.ModelViewSet):
    queryset = Property.objects.all().order_by('name')
    serializer_class = PropertySerializer
    permission_classes = [IsManagerOrAdmin]


class UnitViewSet(viewsets.ModelViewSet):
    queryset = Unit.objects.all().select_related('property').order_by('unit_id')
    serializer_class = UnitSerializer
    permission_classes = [IsManagerOrAdmin]

    def get_queryset(self):
        qs = Unit.objects.all().select_related('property').order_by('unit_id')
        
        # Occupancy controls the user-facing occupied/vacant status.
        status_param = self.request.query_params.get('status')
        if status_param in ('occupied', 'active'):
            qs = qs.filter(is_occupied=True)
        elif status_param in ('vacant', 'inactive'):
            qs = qs.filter(is_occupied=False)

        property_id = self.request.query_params.get('property_id')
        if property_id:
            qs = qs.filter(property_id=property_id)

        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(unit_id__icontains=search) | qs.filter(tenant_name__icontains=search)

        return qs

    @action(detail=True, methods=['post', 'patch'])
    def toggle_status(self, request, pk=None):
        unit = self.get_object()
        new_status = request.data.get('is_occupied', request.data.get('is_active'))
        if new_status is not None:
            if isinstance(new_status, str):
                new_status = new_status.strip().lower() in {'1', 'true', 'yes', 'on'}
            new_status = bool(new_status)
        else:
            new_status = not unit.is_occupied
        effective_month = _parse_month(request.data.get('effective_month') or localdate().strftime('%Y-%m'), 'effective_month')
        if new_status:
            _set_unit_occupied(unit, effective_month)
        else:
            _set_unit_vacant(unit, effective_month)
        return Response(self.get_serializer(unit).data)

    @action(detail=True, methods=['post'])
    def set_vacant(self, request, pk=None):
        unit = self.get_object()
        start_month = _parse_month(request.data.get('start_month'))
        _set_unit_vacant(unit, start_month)
        return Response(self.get_serializer(unit).data)

    @action(detail=True, methods=['post'])
    def set_occupied(self, request, pk=None):
        unit = self.get_object()
        occupied_from = _parse_month(request.data.get('occupied_from'), 'occupied_from')
        _set_unit_occupied(unit, occupied_from)
        return Response(self.get_serializer(unit).data)

    @action(detail=True, methods=['post'])
    def mark_left_unpaid(self, request, pk=None):
        unit = self.get_object()
        month = _parse_month(request.data.get('month'))
        if month > localdate().replace(day=1):
            raise ValidationError({'month': 'A departure cannot be marked in a future month.'})

        with transaction.atomic():
            UnitStatusPeriod.objects.get_or_create(
                unit=unit,
                status='left_unpaid',
                start_month=month,
                defaults={'end_month': month},
            )
            following_month = _next_month(month)
            if not UnitStatusPeriod.objects.filter(
                unit=unit,
                status='vacant',
                start_month__lte=following_month,
            ).filter(Q(end_month__isnull=True) | Q(end_month__gte=following_month)).exists():
                UnitStatusPeriod.objects.create(
                    unit=unit,
                    status='vacant',
                    start_month=following_month,
                )
            unit.is_occupied = False
            unit.save(update_fields=['is_occupied'])
        return Response(self.get_serializer(unit).data)


@api_view(['GET'])
@permission_classes([IsManagerOrAdmin])
def api_rent_sheet(request):
    try:
        year = int(request.query_params.get('year', localdate().year))
    except (TypeError, ValueError):
        year = localdate().year

    property_id = request.query_params.get('property_id')
    property_obj = None
    if property_id:
        property_obj = get_object_or_404(Property, pk=property_id)

    sheet = build_rent_sheet(year=year, property_obj=property_obj)

    # Format rows for JSON serialization
    serialized_rows = []
    for r in sheet['rows']:
        u = r['unit']
        serialized_rows.append({
            'unit': {
                'id': u.id,
                'unit_id': u.unit_id,
                'property_id': u.property_id,
                'property_name': u.property.name if u.property else None,
                'tenant_name': u.tenant_name,
                'tenant_phone': u.tenant_phone,
                'monthly_rate': float(u.monthly_rate),
                'total_paid': float(u.total_paid),
                'current_balance': float(u.current_balance),
                'is_active': u.is_active,
                'is_occupied': u.is_occupied,
            },
            'cells': [{
                'amount': float(c['amount']),
                'recorded_amount': float(c['recorded_amount']),
                'credit_applied': float(c['credit_applied']),
                'balance': float(c['balance']),
                'state': c['state'],
                'status_label': LEDGER_STATUSES[c['state']],
            } for c in r['cells']],
        })

    return Response({
        'year': sheet['year'],
        'property': {'id': sheet['property'].id, 'name': sheet['property'].name} if sheet['property'] else None,
        'months': sheet['months'],
        'rows': serialized_rows,
        'monthly_totals': [float(t) for t in sheet['monthly_totals']],
        'monthly_maximum_possible': [float(t) for t in sheet['monthly_maximum_possible']],
        'maximum_possible': float(sheet['maximum_possible']),
        'recovery': [float(rec) for rec in sheet['recovery']],
        'manager_commission': [float(amount) for amount in sheet['manager_commission']],
    })
