from decimal import Decimal
from types import SimpleNamespace

from django.template.loader import render_to_string
from django.test import SimpleTestCase


class RentSheetTemplateTest(SimpleTestCase):
    def test_master_log_sheet_places_rate_under_unit_id(self):
        unit = SimpleNamespace(unit_id='MSJ 1', monthly_rate=Decimal('200000'), property=None)
        html = render_to_string('includes/rent_sheet.html', {
            'hide_property_column': True,
            'sheet': {
                'property': None,
                'months': [('january', 'January')],
                'rows': [SimpleNamespace(unit=unit, cells=[SimpleNamespace(
                    state='paid-full',
                    status_label='Full payment',
                    recorded_amount=Decimal('200000'),
                    credit_applied=Decimal('0'),
                    balance=Decimal('0'),
                )])],
                'monthly_totals': [Decimal('200000')],
                'monthly_maximum_possible': [Decimal('200000')],
                'recovery': [Decimal('100')],
                'manager_commission': [Decimal('10000')],
            },
        })

        self.assertIn('Unit ID', html)
        self.assertIn('Rate', html)
        self.assertIn('MSJ 1', html)
        self.assertIn('UGX 200000/mo', html)
        self.assertLess(html.index('MSJ 1'), html.index('UGX 200000/mo'))
        self.assertIn('rent-sheet-scroll', html)
        self.assertIn('January', html)
        self.assertNotIn('Property</th>', html)
        self.assertIn('rent-sheet--frozen', html)
        self.assertIn('rent-sheet__unit-col', html)
        self.assertIn('colspan="1"', html)
