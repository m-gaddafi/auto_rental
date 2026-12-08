from datetime import datetime
from decimal import Decimal, InvalidOperation

from django.contrib import messages
from django.contrib.auth.decorators import login_required, user_passes_test
from django.db import IntegrityError, transaction
from django.shortcuts import redirect, render
from django.utils import timezone

def can_paste_payments(user):
    return user.is_authenticated and getattr(user, 'role', '') in ('admin', 'manager')
from apps.units.models import Unit
from .forms import PaymentIngestForm
from .models import RawPayment
from .utils import _payment_row_error, coerce_payment_datetime, parse_mtn_texts, parse_uploaded_payment_rows


PREVIEW_SESSION_KEY = 'payment_import_preview'
PREVIEW_FAILURES_SESSION_KEY = 'payment_import_failures'


def _serialise_payment(parsed):
    """Store preview data in the session without relying on non-JSON types."""
    return {
        **parsed,
        'amount': str(parsed['amount']),
        'balance': str(parsed['balance']) if parsed.get('balance') is not None else None,
        'payment_datetime': parsed['payment_datetime'].isoformat() if parsed.get('payment_datetime') else None,
        'payment_date': parsed['payment_date'].isoformat() if parsed.get('payment_date') else None,
        'payment_time': parsed['payment_time'].isoformat() if parsed.get('payment_time') else None,
    }


def _deserialise_payment(parsed):
    return {
        **parsed,
        'amount': Decimal(parsed['amount']),
        'balance': Decimal(parsed['balance']) if parsed.get('balance') is not None else None,
        'payment_datetime': datetime.fromisoformat(parsed['payment_datetime']) if parsed.get('payment_datetime') else None,
    }


def _session_payment_sort_key(serialised):
    try:
        return datetime.fromisoformat(serialised['payment_datetime'])
    except (KeyError, TypeError, ValueError):
        return datetime.min


@login_required
@user_passes_test(can_paste_payments)
def ingest_payments(request):
    if request.method == 'POST':
        form = PaymentIngestForm(request.POST, request.FILES)
        if form.is_valid():
            raw_text = form.cleaned_data.get('raw_text', '')
            uploaded_file = form.cleaned_data.get('raw_file')
            try:
                if uploaded_file:
                    parsed_payments, failed_rows = parse_uploaded_payment_rows(uploaded_file)
                else:
                    parsed_payments = parse_mtn_texts(raw_text)
                    failed_rows = []
                    valid_payments = []
                    for row_number, parsed in enumerate(parsed_payments, start=1):
                        error = _payment_row_error(parsed)
                        if error:
                            failed_rows.append({'row': row_number, 'reason': error})
                        else:
                            parsed['source_row'] = row_number
                            valid_payments.append(parsed)
                    parsed_payments = valid_payments
            except (ValueError, TypeError, InvalidOperation):
                form.add_error('raw_file', 'The uploaded file could not be parsed as payment data.')
                return render(request, 'payments/ingest.html', {'form': form})
            if not parsed_payments and not failed_rows:
                form.add_error('raw_file', 'No transactions were found in the uploaded file.')
                return render(request, 'payments/ingest.html', {'form': form})
            request.session[PREVIEW_SESSION_KEY] = [_serialise_payment(parsed) for parsed in parsed_payments]
            request.session[PREVIEW_FAILURES_SESSION_KEY] = failed_rows
            return redirect('review_payments')
    else:
        form = PaymentIngestForm()
    return render(request, 'payments/ingest.html', {'form': form})


@login_required
@user_passes_test(can_paste_payments)
def review_payments(request):
    preview = request.session.get(PREVIEW_SESSION_KEY, [])
    failed_rows = request.session.get(PREVIEW_FAILURES_SESSION_KEY, [])
    if not preview and not failed_rows:
        return redirect('ingest_payments')

    preview = sorted(preview, key=_session_payment_sort_key, reverse=True)

    if request.method == 'POST':
        if request.POST.get('action') == 'cancel':
            request.session.pop(PREVIEW_SESSION_KEY, None)
            request.session.pop(PREVIEW_FAILURES_SESSION_KEY, None)
            return redirect('ingest_payments')

        imported_count = 0
        duplicate_rows = []
        failed_rows = list(failed_rows)
        for row_number, serialised in enumerate(preview, start=1):
            try:
                parsed = _deserialise_payment(serialised)
                transaction_id = str(parsed.get('transaction_id') or '').strip()
                if transaction_id and RawPayment.objects.filter(transaction_id=transaction_id).exists():
                    duplicate_rows.append({
                        'row': parsed.get('source_row', row_number),
                        'transaction_id': transaction_id,
                    })
                    continue
                payment_datetime = coerce_payment_datetime(parsed.get('payment_datetime'))
                error = _payment_row_error({
                    'transaction_id': transaction_id,
                    'payment_datetime': payment_datetime,
                    'amount': parsed.get('amount'),
                })
                if error:
                    failed_rows.append({'row': parsed.get('source_row', row_number), 'reason': error})
                    continue
            except (InvalidOperation, TypeError, ValueError):
                failed_rows.append({'row': serialised.get('source_row', row_number), 'reason': 'Invalid receipt data.'})
                continue

            local_datetime = timezone.localtime(payment_datetime)
            try:
                with transaction.atomic():
                    payment = RawPayment.objects.create(
                        transaction_id=transaction_id,
                        payment_datetime=payment_datetime,
                        payment_date=local_datetime.date(),
                        payment_time=local_datetime.time().replace(tzinfo=None),
                        sender_name=parsed.get('sender_name') or '',
                        recipient_name=parsed.get('recipient_name') or '',
                        sender_phone=parsed.get('sender_phone') or '',
                        amount=parsed['amount'],
                        balance=parsed.get('balance'),
                        raw_text=parsed.get('raw_text') or '',
                        status='manual',
                    )
            except IntegrityError:
                duplicate_rows.append({'row': parsed.get('source_row', row_number), 'transaction_id': transaction_id})
                continue
            imported_count += 1
            suggested_unit = None
            if payment.sender_phone:
                suggested_unit = Unit.objects.filter(tenant_phone=payment.sender_phone, is_active=True).first()
            if suggested_unit is None and payment.amount > Decimal('0'):
                suggested_unit = Unit.objects.filter(monthly_rate__gte=payment.amount - Decimal('1000'), monthly_rate__lte=payment.amount + Decimal('1000'), is_active=True).first()
            if suggested_unit:
                payment.matched_unit = suggested_unit
                payment.save(update_fields=['matched_unit'])
        request.session.pop(PREVIEW_SESSION_KEY, None)
        request.session.pop(PREVIEW_FAILURES_SESSION_KEY, None)
        messages.success(
            request,
            f'Import summary: {imported_count} imported, {len(duplicate_rows)} duplicates, {len(failed_rows)} failed.',
        )
        return redirect('pending_confirmations')

    return render(request, 'payments/review.html', {
        'payments': preview,
        'failed_rows': failed_rows,
        'can_import': bool(preview),
    })
