from decimal import Decimal, InvalidOperation
from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import api_view, permission_classes
from accounts.permissions import IsManagerOrAdmin
from rest_framework.response import Response

from apps.units.models import Unit
from .models import RawPayment
from .serializers import RawPaymentSerializer
from .utils import (
    _parse_currency,
    _payment_row_error,
    coerce_payment_datetime,
    parse_mtn_texts,
    parse_uploaded_payment_rows,
)


class RawPaymentViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = RawPayment.objects.all()
    serializer_class = RawPaymentSerializer
    permission_classes = [IsManagerOrAdmin]

    def get_queryset(self):
        qs = super().get_queryset()
        ordering = self.request.query_params.get('ordering', 'newest')
        if ordering == 'oldest':
            qs = qs.order_by(F('payment_datetime').asc(nulls_last=True), 'transaction_id')
        else:
            qs = qs.order_by(F('payment_datetime').desc(nulls_last=True), 'transaction_id')
        status_param = self.request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param)
        search = self.request.query_params.get('search')
        if search:
            qs = qs.filter(
                Q(transaction_id__icontains=search)
                | Q(sender_name__icontains=search)
                | Q(sender_phone__icontains=search)
                | Q(matched_unit__unit_id__icontains=search)
            )
        return qs


@api_view(['POST'])
@permission_classes([IsManagerOrAdmin])
def api_parse_payments(request):
    raw_text = request.data.get('raw_text', '')
    uploaded_file = request.FILES.get('file')

    try:
        if uploaded_file:
            parsed_list, failed_rows = parse_uploaded_payment_rows(uploaded_file)
        elif raw_text:
            parsed_list = parse_mtn_texts(raw_text)
            failed_rows = []
            valid_rows = []
            for row_number, item in enumerate(parsed_list, start=1):
                error = _payment_row_error(item)
                if error:
                    failed_rows.append({'row': row_number, 'reason': error})
                else:
                    item['source_row'] = row_number
                    valid_rows.append(item)
            parsed_list = valid_rows
        else:
            return Response({'detail': 'No text or file provided.'}, status=status.HTTP_400_BAD_REQUEST)
    except (ValueError, TypeError, InvalidOperation) as exc:
        return Response({'detail': f'Parsing failed: {str(exc)}'}, status=status.HTTP_400_BAD_REQUEST)

    preview = []
    for item in parsed_list:
        amount = item.get('amount') or Decimal('0')
        phone = item.get('sender_phone') or ''
        suggested_unit = None

        if phone:
            suggested_unit = Unit.objects.filter(tenant_phone=phone, is_active=True).first()
        if suggested_unit is None and amount > Decimal('0'):
            suggested_unit = Unit.objects.filter(
                monthly_rate__gte=amount - Decimal('1000'),
                monthly_rate__lte=amount + Decimal('1000'),
                is_active=True,
            ).first()

        preview.append({
            'transaction_id': item.get('transaction_id') or '',
            'source_row': item.get('source_row'),
            'payment_datetime': item['payment_datetime'].isoformat() if item.get('payment_datetime') else None,
            'payment_date': str(item['payment_date']) if item.get('payment_date') else None,
            'payment_time': str(item['payment_time']) if item.get('payment_time') else None,
            'sender_name': item.get('sender_name') or '',
            'recipient_name': item.get('recipient_name') or '',
            'sender_phone': phone,
            'amount': float(amount),
            'balance': float(item['balance']) if item.get('balance') is not None else None,
            'raw_text': item.get('raw_text') or '',
            'suggested_unit_id': suggested_unit.id if suggested_unit else None,
            'suggested_unit_name': suggested_unit.unit_id if suggested_unit else None,
        })

    return Response({
        'count': len(preview),
        'transactions': preview,
        'failed_count': len(failed_rows),
        'failed_rows': failed_rows,
    })


@api_view(['POST'])
@permission_classes([IsManagerOrAdmin])
def api_import_payments(request):
    transactions = request.data.get('transactions', [])
    if not isinstance(transactions, list) or not transactions:
        return Response({'detail': 'Transactions list is required.'}, status=status.HTTP_400_BAD_REQUEST)

    imported_count = 0
    duplicates = []
    failed_rows = []

    for row_number, item in enumerate(transactions, start=1):
        source_row = item.get('source_row', row_number) if isinstance(item, dict) else row_number
        if not isinstance(item, dict):
            failed_rows.append({'row': source_row, 'reason': 'Invalid transaction data.'})
            continue

        txn_id = str(item.get('transaction_id') or '').strip()
        if txn_id and RawPayment.objects.filter(transaction_id=txn_id).exists():
            duplicates.append({'row': source_row, 'transaction_id': txn_id})
            continue
        try:
            amount_val = _parse_currency(item.get('amount', ''))
            balance_val = _parse_currency(item['balance']) if item.get('balance') not in (None, '') else None
            payment_datetime = coerce_payment_datetime(
                item.get('payment_datetime'),
                item.get('payment_date'),
                item.get('payment_time'),
            )
        except (InvalidOperation, TypeError, ValueError):
            failed_rows.append({'row': source_row, 'reason': 'Invalid amount, balance, or date-time.'})
            continue

        validation = _payment_row_error({
            'transaction_id': txn_id,
            'payment_datetime': payment_datetime,
            'amount': amount_val,
        })
        if validation:
            failed_rows.append({'row': source_row, 'reason': validation})
            continue

        local_datetime = timezone.localtime(payment_datetime)
        try:
            with transaction.atomic():
                payment = RawPayment.objects.create(
                    transaction_id=txn_id,
                    payment_datetime=payment_datetime,
                    payment_date=local_datetime.date(),
                    payment_time=local_datetime.time().replace(tzinfo=None),
                    sender_name=str(item.get('sender_name') or '').strip(),
                    recipient_name=str(item.get('recipient_name') or '').strip(),
                    sender_phone=str(item.get('sender_phone') or '').strip(),
                    amount=amount_val,
                    balance=balance_val,
                    raw_text=str(item.get('raw_text') or ''),
                    status='manual',
                )
        except IntegrityError:
            duplicates.append({'row': source_row, 'transaction_id': txn_id})
            continue

        unit_id = item.get('matched_unit') or item.get('suggested_unit_id')
        if unit_id:
            try:
                unit = Unit.objects.filter(id=unit_id, is_active=True).first()
            except (TypeError, ValueError):
                unit = None
            if unit:
                payment.matched_unit = unit
                payment.save(update_fields=['matched_unit'])
        if not payment.matched_unit and payment.sender_phone:
            unit = Unit.objects.filter(tenant_phone=payment.sender_phone, is_active=True).first()
            if unit:
                payment.matched_unit = unit
                payment.save(update_fields=['matched_unit'])

        imported_count += 1

    return Response({
        'detail': f'Imported {imported_count}, duplicates {len(duplicates)}, failed {len(failed_rows)}.',
        'imported_count': imported_count,
        'duplicate_count': len(duplicates),
        'duplicates': duplicates,
        'failed_count': len(failed_rows),
        'failed_rows': failed_rows,
    })
