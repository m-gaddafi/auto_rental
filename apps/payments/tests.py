from datetime import datetime
from io import BytesIO
from decimal import Decimal
from zipfile import ZIP_DEFLATED, ZipFile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import CustomUser
from apps.payments.models import RawPayment
from apps.payments.utils import parse_uploaded_payment_rows, parse_uploaded_payments


class PaymentImportTest(TestCase):

    def test_word_table_import_reads_each_transaction_row(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
        <w:tbl>
          <w:tr><w:tc><w:p><w:r><w:t>Id</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Date</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>From handler name</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Amount</w:t></w:r></w:p></w:tc></w:tr>
          <w:tr><w:tc><w:p><w:r><w:t>42503485523</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>08/03/2026, 10:25:06</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>ROBERT HIGENYI</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>UGX 1,050,000</w:t></w:r></w:p></w:tc></w:tr>
          <w:tr><w:tc><w:p><w:r><w:t>42502556654</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>08/03/2026, 09:40:10</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>HANIFAH NAKABALA</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>UGX 100,000</w:t></w:r></w:p></w:tc></w:tr>
        </w:tbl></w:body></w:document>'''
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            archive.writestr('word/document.xml', xml)

        payments = parse_uploaded_payments(SimpleUploadedFile('transactions.docx', output.getvalue()))

        self.assertEqual(len(payments), 2)
        self.assertEqual(payments[0]['transaction_id'], '42503485523')
        self.assertEqual(payments[0]['sender_name'], 'ROBERT HIGENYI')
        self.assertEqual(payments[0]['amount'], Decimal('1050000'))
        self.assertEqual(payments[0]['payment_time'].strftime('%H:%M:%S'), '10:25:06')


    def test_bkgen_word_export_imports_receipt_rows(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>
        <w:tbl>
          <w:tr><w:tc><w:p><w:r><w:t>Id</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Date</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>From handler name</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>To handler name</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Amount</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>Balance</w:t></w:r></w:p></w:tc></w:tr>
          <w:tr><w:tc><w:p><w:r><w:t>42489419123</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>08/02/2026, 17:17:18</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>BETTY KABUWO</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>BK GENERAL SERVICES</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>UGX 250,000</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>UGX 2,068,691</w:t></w:r></w:p></w:tc></w:tr>
        </w:tbl></w:body></w:document>'''
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            archive.writestr('word/document.xml', xml)

        payments = parse_uploaded_payments(SimpleUploadedFile('bkgen.docx', output.getvalue()))

        self.assertEqual(len(payments), 1)
        self.assertEqual(payments[0]['transaction_id'], '42489419123')
        self.assertEqual(payments[0]['payment_date'].isoformat(), '2026-02-08')
        self.assertEqual(payments[0]['payment_time'].strftime('%H:%M:%S'), '17:17:18')
        self.assertEqual(payments[0]['sender_name'], 'BETTY KABUWO')
        self.assertEqual(payments[0]['amount'], Decimal('250000'))
        self.assertEqual(payments[0]['recipient_name'], 'BK GENERAL SERVICES')
        self.assertEqual(payments[0]['balance'], Decimal('2068691'))

    def test_receipt_date_time_uses_configured_day_month_year_format(self):
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(['Id', 'Date', 'From handler name', 'To handler name', 'Amount', 'Balance'])
        sheet.append(['TX-003', '08/03/2026 10:25:06', 'Jane Doe', 'Rental Admin', 'UGX 1,050,000', 'UGX 2,068,691'])
        output = BytesIO()
        workbook.save(output)

        payments, failures = parse_uploaded_payment_rows(
            SimpleUploadedFile('receipts.xlsx', output.getvalue())
        )

        self.assertEqual(failures, [])
        self.assertEqual(payments[0]['payment_datetime'].isoformat(), '2026-03-08T10:25:06')
        self.assertEqual(payments[0]['recipient_name'], 'Rental Admin')
        self.assertEqual(payments[0]['amount'], Decimal('1050000'))
        self.assertEqual(payments[0]['balance'], Decimal('2068691'))

    def test_invalid_upload_rows_are_reported_without_discarding_valid_rows(self):
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(['Id', 'Date', 'From handler name', 'Amount'])
        sheet.append(['TX-VALID', '08/03/2026 10:25:06', 'Jane Doe', 'UGX 10,000'])
        sheet.append(['TX-INVALID', 'not a date', 'John Doe', 'UGX 5,000'])
        output = BytesIO()
        workbook.save(output)

        payments, failures = parse_uploaded_payment_rows(
            SimpleUploadedFile('mixed-receipts.xlsx', output.getvalue())
        )

        self.assertEqual([payment['transaction_id'] for payment in payments], ['TX-VALID'])
        self.assertEqual(len(failures), 1)
        self.assertEqual(failures[0]['row'], 3)
        self.assertIn('Date', failures[0]['reason'])


class PaymentImportAPITest(TestCase):
    def setUp(self):
        self.admin = CustomUser.objects.create_user(
            username='payment-manager',
            password='password',
            role='admin',
        )
        self.client = APIClient()
        self.client.force_authenticate(self.admin)

    def test_manager_cannot_parse_or_import_receipts(self):
        manager = CustomUser.objects.create_user(
            username='receipt-manager',
            password='password',
            role='manager',
        )
        self.client.force_authenticate(manager)

        parse_response = self.client.post('/api/payments/parse/', {'raw_text': 'sample'})
        import_response = self.client.post(
            '/api/payments/import/',
            {'transactions': [{'transaction_id': 'TX-MANAGER', 'amount': '1000'}]},
            format='json',
        )

        self.assertEqual(parse_response.status_code, 403)
        self.assertEqual(import_response.status_code, 403)

    def test_import_reports_duplicates_and_failed_rows_without_updating_duplicates(self):
        existing = RawPayment.objects.create(
            transaction_id='TX-EXISTING',
            amount=Decimal('1000'),
            recipient_name='Original recipient',
        )

        response = self.client.post('/api/payments/import/', {
            'transactions': [
                {
                    'transaction_id': 'TX-EXISTING',
                    'payment_datetime': '2026-03-08T10:25:06',
                    'amount': '1000',
                    'recipient_name': 'Changed recipient',
                },
                {
                    'transaction_id': 'TX-NEW',
                    'payment_datetime': '2026-03-08T10:31:00',
                    'amount': '2000',
                    'balance': '5000',
                },
                {
                    'transaction_id': 'TX-BAD',
                    'payment_datetime': '2026-03-08T10:32:00',
                    'amount': 'not-money',
                },
            ],
        }, format='json')

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data['imported_count'], 1)
        self.assertEqual(response.data['duplicate_count'], 1)
        self.assertEqual(response.data['failed_count'], 1)
        existing.refresh_from_db()
        self.assertEqual(existing.recipient_name, 'Original recipient')
        imported = RawPayment.objects.get(transaction_id='TX-NEW')
        self.assertEqual(imported.payment_datetime, timezone.make_aware(datetime(2026, 3, 8, 10, 31)))
        self.assertEqual(imported.balance, Decimal('5000'))
        queue = self.client.get('/api/confirmations/pending/')
        self.assertEqual(queue.status_code, 200)
        self.assertEqual([payment['transaction_id'] for payment in queue.data], ['TX-NEW'])

    def test_payment_list_orders_by_receipt_time_and_transaction_id(self):
        date_time = timezone.make_aware(datetime(2026, 3, 8, 10, 29))
        RawPayment.objects.create(transaction_id='TX-029', payment_datetime=date_time, amount=Decimal('1000'))
        RawPayment.objects.create(
            transaction_id='TX-031',
            payment_datetime=date_time.replace(minute=31),
            amount=Decimal('1000'),
        )
        RawPayment.objects.create(
            transaction_id='TX-030-B',
            payment_datetime=date_time.replace(minute=30),
            amount=Decimal('1000'),
        )
        RawPayment.objects.create(
            transaction_id='TX-030-A',
            payment_datetime=date_time.replace(minute=30),
            amount=Decimal('1000'),
        )

        newest = self.client.get('/api/payments/').data
        oldest = self.client.get('/api/payments/?ordering=oldest').data

        self.assertEqual(
            [payment['transaction_id'] for payment in newest],
            ['TX-031', 'TX-030-A', 'TX-030-B', 'TX-029'],
        )
        self.assertEqual(
            [payment['transaction_id'] for payment in oldest],
            ['TX-029', 'TX-030-A', 'TX-030-B', 'TX-031'],
        )

    def test_excel_import_returns_one_payment_per_transaction_row(self):
        from openpyxl import Workbook

        workbook = Workbook()
        sheet = workbook.active
        sheet.append(['TxnID', 'Date', 'Time', 'From', 'Tel', 'Amount'])
        sheet.append(['TX-001', '05/08/2026', '14:22', 'Jane Doe', '+256712345678', '500000'])
        sheet.append(['TX-002', '06/08/2026', '15:30', 'John Doe', '+256700000000', '300000'])
        output = BytesIO()
        workbook.save(output)

        payments = parse_uploaded_payments(SimpleUploadedFile('payments.xlsx', output.getvalue()))

        self.assertEqual(len(payments), 2)
        self.assertEqual([payment['transaction_id'] for payment in payments], ['TX-001', 'TX-002'])
        self.assertEqual(payments[0]['amount'], Decimal('500000'))

    def test_word_import_keeps_labeled_paragraphs_as_one_transaction(self):
        xml = '''<?xml version="1.0" encoding="UTF-8"?>
        <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
          <w:body><w:p><w:r><w:t>TxnID: TX-003</w:t></w:r></w:p>
          <w:p><w:r><w:t>Date: 07/08/2026</w:t></w:r></w:p>
          <w:p><w:r><w:t>Time: 10:15</w:t></w:r></w:p>
          <w:p><w:r><w:t>From: Jane Doe</w:t></w:r></w:p>
          <w:p><w:r><w:t>Tel: +256712345678</w:t></w:r></w:p>
          <w:p><w:r><w:t>Amount: UGX 250000</w:t></w:r></w:p>
          </w:body>
        </w:document>'''
        output = BytesIO()
        with ZipFile(output, 'w', ZIP_DEFLATED) as archive:
            archive.writestr('word/document.xml', xml)

        payments = parse_uploaded_payments(SimpleUploadedFile('payments.docx', output.getvalue()))

        self.assertEqual(len(payments), 1)
        self.assertEqual(payments[0]['transaction_id'], 'TX-003')
        self.assertEqual(payments[0]['amount'], Decimal('250000'))
