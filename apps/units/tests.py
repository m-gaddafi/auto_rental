import json
from datetime import date
from decimal import Decimal

from django.test import TestCase
from django.urls import reverse
from django.utils.timezone import localdate

from accounts.models import CustomUser
from apps.masterlog.models import MasterLogEntry
from apps.masterlog.services import MONTHS, build_rent_sheet
from apps.payments.models import RawPayment
from apps.units.forms import PropertyForm, UnitForm
from apps.units.models import Property, Unit, UnitStatusPeriod


class PropertyUnitTest(TestCase):
    def test_unit_can_be_created_under_property(self):
        property_form = PropertyForm(data={'name': 'Sunrise Apartments', 'is_active': 'on'})
        self.assertTrue(property_form.is_valid())
        property_obj = property_form.save()

        unit_form = UnitForm(data={
            'property': property_obj.pk,
            'unit_id': 'A-101',
            'tenant_name': '',
            'tenant_phone': '',
            'monthly_rate': '500000',
            'is_active': 'on',
        })

        self.assertTrue(unit_form.is_valid())
        self.assertEqual(unit_form.save().property, property_obj)

    def test_new_unit_is_included_in_all_twelve_accounting_months(self):
        property_obj = Property.objects.create(name='Accounting Test')
        Unit.objects.create(
            property=property_obj,
            unit_id='A-102',
            monthly_rate='500000',
            is_occupied=True,
        )

        sheet = build_rent_sheet(2026, property_obj=property_obj, today=date(2026, 6, 15))

        self.assertEqual(len(MONTHS), 12)
        self.assertEqual(len(sheet['rows'][0]['cells']), 12)
        self.assertEqual(sheet['rows'][0]['cells'][5]['state'], 'current-unpaid')
        self.assertTrue(all(
            cell['state'] == 'not-paid'
            for index, cell in enumerate(sheet['rows'][0]['cells'])
            if index != 5
        ))

    def test_partial_and_full_payments_get_calculated_statuses(self):
        property_obj = Property.objects.create(name='Payment Test')
        unit = Unit.objects.create(property=property_obj, unit_id='PAY-1', monthly_rate='250000', is_occupied=True)
        self._record_payment(unit, 'march', 2026, '150000', 'TX-PARTIAL')
        self._record_payment(unit, 'june', 2026, '250000', 'TX-FULL')

        sheet = build_rent_sheet(2026, property_obj=property_obj, today=date(2026, 6, 15))
        cells = sheet['rows'][0]['cells']

        self.assertEqual(cells[2]['state'], 'paid-partial')
        self.assertEqual(cells[2]['balance'], Decimal('100000'))
        self.assertEqual(cells[5]['state'], 'paid-full')

    def test_overpayment_carries_forward_across_multiple_months(self):
        property_obj = Property.objects.create(name='Advance Test')
        unit = Unit.objects.create(property=property_obj, unit_id='ADVANCE-1', monthly_rate='250000', is_occupied=True)
        self._record_payment(unit, 'april', 2026, '600000', 'TX-ADVANCE')

        sheet = build_rent_sheet(2026, property_obj=property_obj, today=date(2026, 6, 15))
        cells = sheet['rows'][0]['cells']

        self.assertEqual(cells[3]['state'], 'paid-full')
        self.assertEqual(cells[3]['recorded_amount'], Decimal('600000'))
        self.assertEqual(cells[4]['state'], 'advance')
        self.assertEqual(cells[4]['credit_applied'], Decimal('250000'))
        self.assertEqual(cells[5]['state'], 'advance')
        self.assertEqual(cells[5]['credit_applied'], Decimal('100000'))
        self.assertEqual(cells[5]['balance'], Decimal('150000'))
        self.assertEqual(sheet['monthly_totals'][3], Decimal('600000'))
        self.assertEqual(sheet['manager_commission'][3], Decimal('30000'))

    def test_vacancy_and_unpaid_departure_override_payment_statuses(self):
        property_obj = Property.objects.create(name='Vacancy Test')
        unit = Unit.objects.create(property=property_obj, unit_id='VACANT-1', monthly_rate='250000', is_occupied=False)
        UnitStatusPeriod.objects.create(
            unit=unit,
            status='vacant',
            start_month=date(2026, 4, 1),
        )
        UnitStatusPeriod.objects.create(
            unit=unit,
            status='left_unpaid',
            start_month=date(2026, 5, 1),
            end_month=date(2026, 5, 1),
        )
        self._record_payment(unit, 'may', 2026, '50000', 'TX-LEFT')

        sheet = build_rent_sheet(2026, property_obj=property_obj, today=date(2026, 6, 15))
        cells = sheet['rows'][0]['cells']

        self.assertEqual(cells[3]['state'], 'vacant')
        self.assertEqual(cells[4]['state'], 'left-unpaid')
        self.assertEqual(cells[4]['balance'], Decimal('200000'))
        self.assertEqual(cells[5]['state'], 'vacant')
        self.assertEqual(sheet['monthly_maximum_possible'][3], Decimal('0'))
        self.assertEqual(sheet['monthly_maximum_possible'][4], Decimal('250000'))
        self.assertEqual(sheet['monthly_maximum_possible'][5], Decimal('0'))

    def _record_payment(self, unit, month, year, amount, transaction_id):
        payment = RawPayment.objects.create(transaction_id=transaction_id, amount=amount)
        MasterLogEntry.objects.create(
            payment=payment,
            unit=unit,
            amount_paid=amount,
            status='verified',
            payment_month=month,
            payment_year=year,
        )

    def test_manager_can_record_vacancy_and_unpaid_departure_periods(self):
        manager = CustomUser.objects.create_user(
            username='ledger-manager',
            password='password',
            role='manager',
        )
        property_obj = Property.objects.create(name='Status Control Test')
        vacant_unit = Unit.objects.create(
            property=property_obj,
            unit_id='VACANT-CONTROL',
            monthly_rate='250000',
            is_occupied=True,
        )
        departed_unit = Unit.objects.create(
            property=property_obj,
            unit_id='DEPARTED-CONTROL',
            monthly_rate='250000',
            is_occupied=True,
        )
        month = localdate().strftime('%Y-%m')
        self.client.force_login(manager)

        vacancy_response = self.client.post(
            reverse('unit-set-vacant', args=[vacant_unit.pk]),
            data=json.dumps({'start_month': month}),
            content_type='application/json',
        )
        departure_response = self.client.post(
            reverse('unit-mark-left-unpaid', args=[departed_unit.pk]),
            data=json.dumps({'month': month}),
            content_type='application/json',
        )
        sheet_response = self.client.get(
            reverse('api_rent_sheet'),
            {'year': localdate().year, 'property_id': property_obj.pk},
        )

        self.assertEqual(vacancy_response.status_code, 200)
        self.assertEqual(departure_response.status_code, 200)
        self.assertEqual(sheet_response.status_code, 200)
        self.assertTrue(
            UnitStatusPeriod.objects.filter(
                unit=vacant_unit,
                status='vacant',
                start_month=localdate().replace(day=1),
            ).exists()
        )
        self.assertTrue(
            UnitStatusPeriod.objects.filter(
                unit=departed_unit,
                status='left_unpaid',
                start_month=localdate().replace(day=1),
                end_month=localdate().replace(day=1),
            ).exists()
        )
        rows = {row['unit']['unit_id']: row for row in sheet_response.json()['rows']}
        current_index = localdate().month - 1
        self.assertEqual(rows[vacant_unit.unit_id]['cells'][current_index]['state'], 'vacant')
        self.assertEqual(rows[departed_unit.unit_id]['cells'][current_index]['state'], 'left-unpaid')

    def test_property_sheet_only_contains_its_own_units(self):
        msj = Property.objects.create(name='Test MSJ')
        kcv = Property.objects.create(name='Test KCV')
        Unit.objects.create(property=msj, unit_id='TEST-MSJ-1', monthly_rate='250000')
        Unit.objects.create(property=kcv, unit_id='TEST-KCV-1', monthly_rate='300000')

        sheet = build_rent_sheet(2026, msj)

        self.assertEqual([row['unit'].unit_id for row in sheet['rows']], ['TEST-MSJ-1'])


class DashboardTest(TestCase):
    def test_dashboard_identifies_the_user_and_shows_collection_rate_range(self):
        user = CustomUser.objects.create_user(username='rental-user', password='password')
        Unit.objects.create(
            unit_id='LOW-RATE',
            monthly_rate=Decimal('100000.00'),
            is_occupied=True,
        )
        Unit.objects.create(
            unit_id='HIGH-RATE',
            monthly_rate=Decimal('999999.00'),
            is_occupied=True,
        )

        self.client.force_login(user)
        response = self.client.get(reverse('dashboard'))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Signed in as')
        self.assertContains(response, 'rental-user')
        self.assertContains(response, 'Collection rates')
        self.assertEqual(response.context['lowest_rate'], Decimal('100000.00'))
        self.assertEqual(response.context['highest_rate'], Decimal('999999.00'))
        self.assertNotContains(response, 'Unit balances')
        self.assertNotContains(response, 'Recent confirmed entries')
