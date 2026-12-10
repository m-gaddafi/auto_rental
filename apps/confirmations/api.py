from decimal import Decimal
from django.db import transaction
from django.db.models import F
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404
from django.utils.timezone import now
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from accounts.permissions import IsAdmin, IsManagerOrAdmin, is_admin
from rest_framework.response import Response

from apps.masterlog.services import sync_master_log
from apps.payments.models import RawPayment
from apps.payments.serializers import RawPaymentSerializer
from apps.units.models import Unit
from .models import Confirmation, OtherPaymentAllocation, PaymentAllocation
from .serializers import ConfirmationSerializer


@api_view(['GET'])
@permission_classes([IsManagerOrAdmin])
def api_pending_confirmations(request):
    rejected_confirmations = Confirmation.objects.filter(verification_status='rejected').order_by('-verified_at')
    ordering = request.query_params.get('ordering', 'newest')
    payment_order = (
        F('payment_datetime').asc(nulls_last=True)
        if ordering == 'oldest'
        else F('payment_datetime').desc(nulls_last=True)
    )
    payments = (
        RawPayment.objects.filter(status='manual')
        .prefetch_related(
            Prefetch('confirmations', queryset=rejected_confirmations, to_attr='rejected_confirmations')
        )
        .order_by(payment_order, 'transaction_id')
    )

    results = []
    for p in payments:
        p_data = RawPaymentSerializer(p).data
        rejected_list = getattr(p, 'rejected_confirmations', [])
        if is_admin(request.user) or request.user.role != 'manager':
            rejected_list = []
        p_data['rejected_confirmations'] = [
            {
                'id': r.id,
                'comment': r.confirmation_comment,
                'rejection_comment': r.rejection_comment,
                'verified_by': r.verified_by,
                'verified_at': r.verified_at,
            }
            for r in rejected_list
        ]
        results.append(p_data)

    return Response(results)


@api_view(['POST'])
@permission_classes([IsManagerOrAdmin])
def api_create_confirmation(request):
    data = request.data
    payment_id = data.get('payment_id')
    if not payment_id:
        return Response({'detail': 'payment_id is required.'}, status=status.HTTP_400_BAD_REQUEST)

    payment = get_object_or_404(RawPayment, pk=payment_id)
    comment = str(data.get('confirmation_comment') or '').strip()
    if not comment:
        return Response(
            {'detail': 'Add the comment or note.'},
            status=status.HTTP_400_BAD_REQUEST,
        )
    allocations_data = data.get('allocations', [])

    if not allocations_data:
        return Response(
            {'detail': 'Add at least one unit allocation row before submitting.'},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Validate allocations and sum
    if not isinstance(allocations_data, list):
        return Response({'detail': 'Allocations must be a list.'}, status=status.HTTP_400_BAD_REQUEST)

    total_allocated = Decimal('0')
    parsed_allocations = []
    for item in allocations_data:
        if not isinstance(item, dict):
            return Response({'detail': 'Each allocation must be an object.'}, status=status.HTTP_400_BAD_REQUEST)
        unit_id = item.get('unit')
        try:
            amount_val = Decimal(str(item.get('amount', 0)))
            other_amount = Decimal(str(item.get('others_amount') or 0))
        except (ArithmeticError, TypeError, ValueError):
            return Response({'detail': 'Allocation and Others amounts must be valid numbers.'}, status=status.HTTP_400_BAD_REQUEST)
        if not amount_val.is_finite() or not other_amount.is_finite() or amount_val < 0 or other_amount < 0:
            return Response({'detail': 'Allocation amounts cannot be negative.'}, status=status.HTTP_400_BAD_REQUEST)
        other_reason = str(item.get('others_reason') or '').strip()
        if other_amount > 0 and not other_reason:
            return Response({'detail': 'A reason is required when an Others amount is entered.'}, status=status.HTTP_400_BAD_REQUEST)
        tag = item.get('allocation_tag') or item.get('tag') or 'part'
        month = item.get('payment_month') or item.get('month') or ''
        year_val = item.get('payment_year') or item.get('year') or now().year

        try:
            unit = Unit.objects.filter(pk=unit_id, is_active=True).first()
            year = int(year_val)
        except (TypeError, ValueError):
            return Response({'detail': f'Invalid unit or year in allocation row.'}, status=status.HTTP_400_BAD_REQUEST)
        if not unit:
            return Response({'detail': f'Unit #{unit_id} not found.'}, status=status.HTTP_400_BAD_REQUEST)

        total_allocated += amount_val + other_amount
        parsed_allocations.append({
            'unit': unit,
            'amount': amount_val,
            'other_amount': other_amount,
            'other_reason': other_reason,
            'tag': tag,
            'month': month,
            'year': year,
            'comment': item.get('comment', '').strip(),
        })

    if total_allocated != Decimal(str(payment.amount)):
        return Response(
            {
                'detail': f'The allocation total of UGX {total_allocated:,} must match the payment amount of UGX {payment.amount:,}.'
            },
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        confirmation = Confirmation.objects.create(
            payment=payment,
            selected_unit=parsed_allocations[0]['unit'] if parsed_allocations else None,
            confirmation_comment=comment,
            confirmed_by=request.user.username if request.user.is_authenticated else 'Manager',
        )

        for alloc in parsed_allocations:
            payment_allocation = PaymentAllocation.objects.create(
                confirmation=confirmation,
                unit=alloc['unit'],
                amount=alloc['amount'],
                allocation_tag=alloc['tag'],
                payment_month=alloc['month'],
                payment_year=alloc['year'],
                comment=alloc['comment'],
            )
            if alloc['other_amount'] > 0:
                OtherPaymentAllocation.objects.create(
                    payment=payment,
                    unit=alloc['unit'],
                    payment_allocation=payment_allocation,
                    amount=alloc['other_amount'],
                    reason=alloc['other_reason'],
                )

        payment.matched_unit = parsed_allocations[0]['unit'] if parsed_allocations else None
        payment.status = 'manager_reviewed'
        payment.save(update_fields=['matched_unit', 'status'])

    return Response(ConfirmationSerializer(confirmation).data, status=status.HTTP_201_CREATED)


@api_view(['GET'])
@permission_classes([IsAdmin])
def api_pending_verifications(request):
    confirmations = Confirmation.objects.filter(verification_status='pending')
    if request.query_params.get('has_others', '').lower() in ('true', '1', 'yes'):
        confirmations = confirmations.filter(allocations__other_allocation__isnull=False).distinct()
    ordering = request.query_params.get('ordering', 'newest')
    payment_order = (
        F('payment__payment_datetime').asc(nulls_last=True)
        if ordering == 'oldest'
        else F('payment__payment_datetime').desc(nulls_last=True)
    )
    confirmations = (
        confirmations
        .select_related('payment', 'selected_unit')
        .prefetch_related('allocations__unit', 'allocations__other_allocation')
        .order_by(payment_order, 'payment__transaction_id', 'id')
    )
    return Response(ConfirmationSerializer(confirmations, many=True).data)


@api_view(['POST'])
@permission_classes([IsAdmin])
def api_verify_confirmation(request, confirmation_id):
    confirmation = get_object_or_404(Confirmation, pk=confirmation_id)
    with transaction.atomic():
        confirmation.verification_status = 'verified'
        confirmation.verified_by = request.user.username if request.user.is_authenticated else 'Admin'
        confirmation.verified_at = now()
        confirmation.save(update_fields=['verification_status', 'verified_by', 'verified_at'])

        payment = confirmation.payment
        payment.status = 'confirmed'
        payment.save(update_fields=['status'])

        sync_master_log(confirmation)

    return Response({'detail': 'Payment successfully verified and logged to Master Ledger.'})


@api_view(['POST'])
@permission_classes([IsAdmin])
def api_reject_confirmation(request, confirmation_id):
    confirmation = get_object_or_404(Confirmation, pk=confirmation_id)
    rejection_comment = request.data.get('rejection_comment', '').strip()

    if not rejection_comment:
        return Response({'detail': 'Rejection comment is required.'}, status=status.HTTP_400_BAD_REQUEST)

    with transaction.atomic():
        confirmation.verification_status = 'rejected'
        confirmation.rejection_comment = rejection_comment
        confirmation.verified_by = request.user.username if request.user.is_authenticated else 'Admin'
        confirmation.verified_at = now()
        confirmation.save(update_fields=['verification_status', 'rejection_comment', 'verified_by', 'verified_at'])

        confirmation.payment.status = 'manual'
        confirmation.payment.save(update_fields=['status'])

    return Response({'detail': 'Confirmation rejected and sent back to manual review.'})
