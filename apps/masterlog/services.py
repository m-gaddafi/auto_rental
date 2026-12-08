from calendar import month_name
from datetime import date
from decimal import Decimal

from django.db.models import Sum
from django.utils.timezone import localdate

from apps.units.models import Unit, UnitStatusPeriod

from .models import MasterLogEntry


MONTHS = [(month_name[number].lower(), month_name[number]) for number in range(1, 13)]
LEDGER_STATUSES = {
    'paid-full': 'Settled',
    'paid-partial': 'Partial payment',
    'not-paid': 'Not paid',
    'current-unpaid': 'Awaiting payment',
    'advance': 'Covered by advance',
    'vacant': 'Vacant',
    'left-unpaid': 'Left without paying',
}
MANAGER_COMMISSION_RATE = Decimal('0.05')


def sync_master_log(confirmation):
    """Replace the payment's master-log rows with its verified allocations."""
    payment = confirmation.payment
    MasterLogEntry.objects.filter(payment=payment).delete()

    allocations = list(confirmation.allocations.select_related('unit'))
    if allocations:
        MasterLogEntry.objects.bulk_create([
            MasterLogEntry(
                payment=payment,
                unit=allocation.unit,
                tenant_name=payment.sender_name,
                amount_paid=allocation.amount,
                status='verified',
                payment_status='partial',
                payment_month=allocation.payment_month,
                payment_year=allocation.payment_year,
                confirmation_tag=allocation.allocation_tag,
                confirmation_comment=confirmation.confirmation_comment,
            )
            for allocation in allocations
        ])
        _refresh_allocation_accounting(allocations)
        return

    MasterLogEntry.objects.create(
        payment=payment,
        unit=confirmation.selected_unit,
        tenant_name=payment.sender_name,
        amount_paid=payment.amount,
        status='verified',
        payment_status=confirmation.payment_status,
        payment_month=confirmation.payment_month,
        payment_year=confirmation.payment_year,
        confirmation_tag=confirmation.confirmation_tag,
        confirmation_comment=confirmation.confirmation_comment,
    )


def _refresh_allocation_accounting(allocations):
    affected_periods = {
        (allocation.unit_id, allocation.payment_month, allocation.payment_year)
        for allocation in allocations
        if allocation.unit_id and allocation.payment_month and allocation.payment_year
    }
    for unit_id, month, year in affected_periods:
        entries = MasterLogEntry.objects.filter(
            unit_id=unit_id,
            payment_month=month,
            payment_year=year,
            status='verified',
        )
        total = entries.aggregate(total=Sum('amount_paid'))['total'] or Decimal('0')
        rate = Unit.objects.only('monthly_rate').get(pk=unit_id).monthly_rate
        payment_status = 'overpayment' if total > rate else 'full' if total == rate else 'partial'
        entries.update(payment_status=payment_status)


def _month_start(year, month_number):
    return date(year, month_number, 1)


def _period_contains(period, month):
    return period.start_month <= month and (period.end_month is None or period.end_month >= month)


def _unit_is_vacant(unit, month, periods, today):
    if any(
        period.status == 'vacant' and _period_contains(period, month)
        for period in periods
    ):
        return True

    has_open_vacancy = any(
        period.status == 'vacant' and period.end_month is None
        for period in periods
    )
    return not unit.is_occupied and not has_open_vacancy and month >= _month_start(today.year, today.month)


def build_rent_sheet(year=None, property_obj=None, today=None):
    """Build the spreadsheet-style rental view, optionally for one property."""
    today = today or localdate()
    year = year or today.year
    units_query = Unit.objects.all().select_related('property')
    if property_obj is not None:
        units_query = units_query.filter(property=property_obj)
    units = list(units_query.order_by('property__name', 'unit_id'))
    unit_ids = [unit.id for unit in units]
    month_totals = {}
    if unit_ids:
        month_totals = {
            (entry['unit_id'], entry['payment_year'], entry['payment_month']): entry['total']
            for entry in (
                MasterLogEntry.objects.filter(
                    unit_id__in=unit_ids,
                    payment_year__lte=year,
                    status='verified',
                )
                .values('unit_id', 'payment_year', 'payment_month')
                .annotate(total=Sum('amount_paid'))
            )
        }

    periods_by_unit = {unit_id: [] for unit_id in unit_ids}
    for period in UnitStatusPeriod.objects.filter(
        unit_id__in=unit_ids,
        start_month__year__lte=year,
    ):
        periods_by_unit[period.unit_id].append(period)

    rows = []
    monthly_totals = [Decimal('0') for _ in MONTHS]
    monthly_maximum_possible = [Decimal('0') for _ in MONTHS]
    current_month = _month_start(today.year, today.month)

    for unit in units:
        periods = periods_by_unit[unit.id]
        carry_forward = Decimal('0')
        cells_by_key = {}

        prior_years = [
            payment_year
            for unit_id, payment_year, _ in month_totals
            if unit_id == unit.id and payment_year and payment_year < year
        ]
        first_year = min(prior_years + [year])

        for payment_year in range(first_year, year + 1):
            for month_number, (month_key, _) in enumerate(MONTHS, start=1):
                month = _month_start(payment_year, month_number)
                raw_amount = month_totals.get((unit.id, payment_year, month_key), Decimal('0')) or Decimal('0')
                is_vacant = _unit_is_vacant(unit, month, periods, today)
                left_unpaid = any(
                    period.status == 'left_unpaid' and period.start_month == month
                    for period in periods
                )

                if is_vacant and not left_unpaid:
                    cell = {
                        'amount': raw_amount,
                        'recorded_amount': raw_amount,
                        'credit_applied': Decimal('0'),
                        'balance': Decimal('0'),
                        'state': 'vacant',
                    }
                else:
                    credit_applied = min(carry_forward, unit.monthly_rate)
                    available = carry_forward + raw_amount
                    applied = min(available, unit.monthly_rate)
                    balance = max(unit.monthly_rate - available, Decimal('0'))
                    carry_forward = max(available - unit.monthly_rate, Decimal('0'))

                    if left_unpaid:
                        state = 'left-unpaid'
                    elif credit_applied > 0:
                        state = 'advance'
                    elif applied >= unit.monthly_rate and unit.monthly_rate > 0:
                        state = 'paid-full'
                    elif applied > 0:
                        state = 'paid-partial'
                    elif month == current_month:
                        state = 'current-unpaid'
                    else:
                        state = 'not-paid'

                    cell = {
                        'amount': raw_amount,
                        'recorded_amount': raw_amount,
                        'credit_applied': credit_applied,
                        'balance': balance,
                        'state': state,
                    }

                if payment_year == year:
                    cells_by_key[month_key] = cell
                    month_index = month_number - 1
                    monthly_totals[month_index] += raw_amount
                    if not is_vacant or left_unpaid:
                        monthly_maximum_possible[month_index] += unit.monthly_rate

        rows.append({
            'unit': unit,
            'cells': [cells_by_key[key] for key, _ in MONTHS],
        })

    recovery = [
        (total / maximum * Decimal('100')) if maximum else Decimal('0')
        for total, maximum in zip(monthly_totals, monthly_maximum_possible)
    ]
    manager_commission = [total * MANAGER_COMMISSION_RATE for total in monthly_totals]
    return {
        'year': year,
        'property': property_obj,
        'months': MONTHS,
        'rows': rows,
        'monthly_totals': monthly_totals,
        'monthly_maximum_possible': monthly_maximum_possible,
        'maximum_possible': sum((unit.monthly_rate for unit in units), Decimal('0')),
        'recovery': recovery,
        'manager_commission': manager_commission,
    }
