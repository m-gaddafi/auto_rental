import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from io import BytesIO
from zipfile import ZipFile
from xml.etree import ElementTree

from django.conf import settings
from django.utils import dateparse, timezone


def _parse_labeled_text(text: str):
    return parse_single_mtn_text(text)


def _normalise_header(value):
    return re.sub(r'[^a-z0-9]', '', str(value or '').lower())


def _parse_time(value):
    if isinstance(value, datetime):
        return value.time()
    if isinstance(value, time):
        return value
    if value in ('', None):
        return None
    for time_format in settings.PAYMENT_RECEIPT_TIME_FORMATS:
        try:
            return datetime.strptime(str(value).strip(), time_format).time()
        except ValueError:
            continue
    return None


def _parse_date(value):
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value in ('', None):
        return None
    for date_format in settings.PAYMENT_RECEIPT_DATE_FORMATS:
        try:
            return datetime.strptime(str(value).strip(), date_format).date()
        except ValueError:
            continue
    return None


def _parse_date_time(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return None
    normalized = str(value or '').strip().replace('\xa0', ' ')
    normalized = re.sub(r'\s*,\s*', ' ', normalized)
    try:
        return datetime.strptime(normalized, settings.PAYMENT_RECEIPT_DATETIME_FORMAT)
    except ValueError:
        for date_format in settings.PAYMENT_RECEIPT_DATE_FORMATS:
            for time_format in settings.PAYMENT_RECEIPT_TIME_FORMATS:
                try:
                    return datetime.strptime(normalized, f'{date_format} {time_format}')
                except ValueError:
                    continue
    return None


def coerce_payment_datetime(payment_datetime=None, payment_date=None, payment_time=None):
    if isinstance(payment_datetime, datetime):
        parsed = payment_datetime
    elif payment_datetime:
        value = str(payment_datetime).strip()
        parsed = dateparse.parse_datetime(value) or _parse_date_time(value)
    else:
        parsed_date = (dateparse.parse_date(str(payment_date)) or _parse_date(payment_date)) if payment_date else None
        parsed_time = (dateparse.parse_time(str(payment_time)) or _parse_time(payment_time)) if payment_time else None
        parsed = datetime.combine(parsed_date, parsed_time) if parsed_date and parsed_time else None
    if parsed and timezone.is_naive(parsed):
        parsed = timezone.make_aware(parsed, timezone.get_default_timezone())
    return parsed


def _parse_spreadsheet_row(headers, values):
    aliases = {
        'transaction_id': {'txnid', 'transactionid', 'transaction', 'transid', 'id'},
        'payment_date': {'date', 'paymentdate'},
        'payment_time': {'time', 'paymenttime'},
        'sender_name': {'from', 'sender', 'sendername', 'name', 'fromhandlername', 'senderhandlername', 'payername'},
        'recipient_name': {'to', 'recipient', 'recipientname', 'tohandlername', 'tohandler'},
        'sender_phone': {'tel', 'phone', 'senderphone', 'telephone'},
        'amount': {'amount', 'paymentamount', 'amountpaid'},
        'balance': {'balance', 'accountbalance', 'remainingbalance'},
    }
    data = {key: '' for key in aliases}
    for header, value in zip(headers, values):
        normalised = _normalise_header(header)
        target = next((key for key, names in aliases.items() if normalised in names), None)
        if target:
            data[target] = value

    payment_datetime = _parse_date_time(data['payment_date'])
    if payment_datetime is None:
        payment_date = _parse_date(data['payment_date'])
        payment_time = _parse_time(data['payment_time'])
        if payment_date and payment_time:
            payment_datetime = datetime.combine(payment_date, payment_time)
    elif data['payment_time'] not in ('', None):
        payment_time = _parse_time(data['payment_time'])
        if payment_time:
            payment_datetime = datetime.combine(payment_datetime.date(), payment_time)

    raw_text = '\n'.join(f'{key}: {value}' for key, value in data.items() if value not in ('', None))
    parsed = {
        'transaction_id': str(data['transaction_id'] or '').strip(),
        'payment_datetime': payment_datetime,
        'payment_date': payment_datetime.date() if payment_datetime else None,
        'payment_time': payment_datetime.time() if payment_datetime else None,
        'sender_name': str(data['sender_name'] or '').strip(),
        'recipient_name': str(data['recipient_name'] or '').strip(),
        'sender_phone': str(data['sender_phone'] or '').strip(),
        'amount': Decimal('0'),
        'balance': None,
        'raw_text': raw_text,
    }
    if data['amount'] not in ('', None):
        parsed['amount'] = _parse_currency(data['amount'])
    if data['balance'] not in ('', None):
        parsed['balance'] = _parse_currency(data['balance'])
    return parsed


def _parse_currency(value):
    normalized = str(value).replace('\xa0', ' ').replace(',', '').strip()
    normalized = re.sub(r'(?i)UGX\s*', '', normalized).strip()
    return Decimal(normalized)


def _payment_row_error(payment):
    if not payment.get('transaction_id'):
        return 'Missing transaction Id.'
    if not payment.get('payment_datetime'):
        return f'Missing or invalid Date; expected {settings.PAYMENT_RECEIPT_DATETIME_FORMAT}.'
    amount = payment.get('amount')
    if amount is None or not amount.is_finite() or amount <= 0:
        return 'Missing or invalid Amount.'
    return ''


def _is_valid_uploaded_payment(payment):
    return not _payment_row_error(payment)


def _parse_rows(headers, rows, first_row_number):
    parsed = []
    failures = []
    for row_number, row in enumerate(rows, start=first_row_number):
        if not any(value not in (None, '') for value in row):
            continue
        try:
            payment = _parse_spreadsheet_row(headers, row)
            error = _payment_row_error(payment)
            if error:
                failures.append({'row': row_number, 'reason': error})
            else:
                payment['source_row'] = row_number
                parsed.append(payment)
        except (InvalidOperation, TypeError, ValueError) as exc:
            failures.append({'row': row_number, 'reason': f'Unreadable receipt row: {exc}'})
    return parsed, failures


def parse_uploaded_payment_rows(uploaded_file):
    filename = uploaded_file.name.lower()
    content = uploaded_file.read()
    if filename.endswith('.xlsx'):
        from openpyxl import load_workbook

        workbook = load_workbook(filename=BytesIO(content), read_only=True, data_only=True)
        worksheet = workbook.active
        rows = list(worksheet.iter_rows(values_only=True))
        if not rows:
            return [], []
        headers = rows[0]
        return _parse_rows(headers, rows[1:], 2)

    if filename.endswith('.docx'):
        namespace = {'w': 'http://schemas.openxmlformats.org/wordprocessingml/2006/main'}
        with ZipFile(BytesIO(content)) as archive:
            document = ElementTree.fromstring(archive.read('word/document.xml'))
        paragraphs = []
        for paragraph in document.findall('.//w:body/w:p', namespace):
            text = ''.join(node.text or '' for node in paragraph.findall('.//w:t', namespace))
            if text.strip():
                paragraphs.append(text)
        parsed = []
        failures = []
        row_number = 1
        for table in document.findall('.//w:tbl', namespace):
            rows = table.findall('./w:tr', namespace)
            if not rows:
                continue
            headers = [
                ''.join(node.text or '' for node in cell.findall('.//w:t', namespace))
                for cell in rows[0].findall('./w:tc', namespace)
            ]
            table_payments, table_failures = _parse_rows(
                headers,
                [
                    [''.join(node.text or '' for node in cell.findall('.//w:t', namespace)) for cell in row.findall('./w:tc', namespace)]
                    for row in rows[1:]
                ],
                row_number + 1,
            )
            parsed.extend(table_payments)
            failures.extend(table_failures)
            row_number += len(rows)
        if parsed or failures:
            return parsed, failures

        # Some Word receipt exports contain plain paragraphs rather than tables.
        paragraph_text = '\n'.join(paragraphs)
        parsed = parse_mtn_texts(paragraph_text)
        valid = []
        for row_number, payment in enumerate(parsed, start=1):
            error = _payment_row_error(payment)
            if error:
                failures.append({'row': row_number, 'reason': error})
            else:
                payment['source_row'] = row_number
                valid.append(payment)
        return valid, failures

    raise ValueError('Unsupported file type. Upload a .docx or .xlsx file.')


def parse_uploaded_payments(uploaded_file):
    payments, _ = parse_uploaded_payment_rows(uploaded_file)
    return payments


def parse_single_mtn_text(text: str):
    data = {
        'transaction_id': '',
        'payment_datetime': None,
        'payment_date': None,
        'payment_time': None,
        'sender_name': '',
        'sender_phone': '',
        'recipient_name': '',
        'amount': Decimal('0'),
        'balance': None,
        'raw_text': text,
    }

    txn_match = re.search(r'TxnID:\s*([^\s]+)', text, re.I)
    if txn_match:
        data['transaction_id'] = txn_match.group(1).strip()

    date_match = re.search(r'Date:\s*(\d{1,2}[/-]\d{1,2}[/-]\d{2,4})', text)
    if date_match:
        data['payment_date'] = _parse_date(date_match.group(1))

    time_match = re.search(r'Time:\s*(\d{1,2}:\d{2}(?::\d{2})?)', text)
    if time_match:
        data['payment_time'] = _parse_time(time_match.group(1))

    if data['payment_date'] and data['payment_time']:
        data['payment_datetime'] = datetime.combine(data['payment_date'], data['payment_time'])

    sender_match = re.search(r'From:\s*([^\n]+)', text, re.I)
    if sender_match:
        data['sender_name'] = re.split(r'\s+(?:Tel|Phone|To|Amount|Balance):', sender_match.group(1), maxsplit=1, flags=re.I)[0].strip()

    recipient_match = re.search(r'To:\s*([^\n]+)', text, re.I)
    if recipient_match:
        data['recipient_name'] = re.split(r'\s+(?:Tel|Phone|Amount|Balance):', recipient_match.group(1), maxsplit=1, flags=re.I)[0].strip()

    phone_match = re.search(r'Tel:\s*([0-9+\s]+)', text, re.I)
    if phone_match:
        data['sender_phone'] = phone_match.group(1).strip()

    amount_match = re.search(r'Amount:\s*UGX\s*([0-9,\.]+)', text, re.I)
    if amount_match:
        data['amount'] = Decimal(amount_match.group(1).replace(',', ''))

    balance_match = re.search(r'Balance:\s*UGX\s*([0-9,\.]+)', text, re.I)
    if balance_match:
        data['balance'] = Decimal(balance_match.group(1).replace(',', ''))

    return data


def parse_mtn_text(raw_text: str):
    payments = parse_mtn_texts(raw_text)
    return payments[0] if payments else parse_single_mtn_text(raw_text)


def parse_mtn_texts(raw_text: str):
    text = raw_text or ''
    blocks = re.split(r'(?=TxnID:\s*)', text.strip())
    parsed = []
    for block in blocks:
        block = block.strip()
        if not block:
            continue
        parsed.append(parse_single_mtn_text(block))
    if not parsed and text:
        parsed.append(parse_single_mtn_text(text))
    return parsed
