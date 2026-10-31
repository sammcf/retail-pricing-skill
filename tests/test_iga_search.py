import io
import json
import unittest
from unittest.mock import patch

from iga_search import format_table, parse_price, search_iga


class ParsePriceTests(unittest.TestCase):
    def test_numeric_values_and_dollar_labels(self):
        for value, expected in [(7, 7.0), (7.3, 7.3), ('7.30', 7.3),
                                ('$7.30', 7.3), (' $ 1,234.50 ', 1234.5),
                                (0, 0.0), ('0.00', 0.0)]:
            with self.subTest(value=value):
                actual = parse_price(value)
                self.assertIsInstance(actual, float)
                self.assertEqual(actual, expected)

    def test_unit_prices_keep_amount_in_original_denominator(self):
        for value, expected in [('$3.65/l', 3.65), ('$0.93 / 100g', .93),
                                ('$12.50/kg', 12.5), ('$1.20/each', 1.2),
                                ('$1,234.50/kg', 1234.5), (3.65, 3.65),
                                ('$0.00/l', 0.0)]:
            with self.subTest(value=value):
                self.assertEqual(parse_price(value, unit_price=True), expected)

    def test_missing_malformed_and_non_finite_values_are_null(self):
        for value in [None, '', 'N/A', 'free', {}, [], True, False, -1,
                      float('nan'), float('inf'), float('-inf'), 10**1000, 'NaN',
                      'Infinity', '$1,23.45', '$3.65/', '$3.65/ ',
                      '3.65 dollars', '€3.65', '65c/100g', '$-1/kg']:
            with self.subTest(value=value):
                self.assertIsNone(parse_price(value, unit_price=True))

    def test_selling_price_rejects_unit_label(self):
        self.assertIsNone(parse_price('$3.65/l'))


class SearchTests(unittest.TestCase):
    def search_items(self, items):
        response = io.BytesIO(json.dumps({'items': items, 'total': len(items)}).encode())
        with patch('iga_search.urllib.request.urlopen', return_value=response):
            return search_iga('milk')

    def test_normalizes_all_price_fields_and_preserves_display(self):
        result = self.search_items([{
            'name': 'Milk', 'brand': 'Brand', 'productId': '123',
            'priceNumeric': '7.30', 'wasPriceNumeric': '8.20',
            'pricePerUnit': '$3.65/l', 'unitOfSize': {'size': 2, 'abbreviation': 'l'},
        }])
        product = result['products'][0]
        for key, expected in [('price', 7.3), ('was_price', 8.2), ('unit_price', 3.65)]:
            self.assertIsInstance(product[key], float)
            self.assertEqual(product[key], expected)
        self.assertEqual(product['unit_measure'], '$3.65/l')
        self.assertEqual(product['size'], '2l')
        table = format_table(result)
        self.assertIn('$7.30 (was $8.20)', table)
        self.assertIn('$3.65/l', table)
        json.dumps(result, allow_nan=False)

    def test_null_fields_and_invalid_prices_are_safe(self):
        result = self.search_items([{'name': 'Unavailable', 'unitOfSize': None,
                                    'image': None, 'priceNumeric': 'N/A',
                                    'wasPriceNumeric': 'NaN', 'pricePerUnit': None}])
        product = result['products'][0]
        for field in ['price', 'was_price', 'unit_price', 'unit_measure', 'image_url']:
            self.assertIsNone(product[field])
        self.assertIn('N/A', format_table(result))
        json.dumps(result, allow_nan=False)

    def test_zero_previous_price_remains_absent_but_other_zeroes_survive(self):
        product = self.search_items([{'priceNumeric': '0', 'wasPriceNumeric': '0',
                                      'pricePerUnit': '$0.00/l'}])['products'][0]
        self.assertEqual(product['price'], 0.0)
        self.assertEqual(product['unit_price'], 0.0)
        self.assertIsNone(product['was_price'])

    def test_unrecognized_unit_label_is_preserved_without_guessing(self):
        product = self.search_items([{'pricePerUnit': '65c/100g'}])['products'][0]
        self.assertIsNone(product['unit_price'])
        self.assertEqual(product['unit_measure'], '65c/100g')


if __name__ == '__main__':
    unittest.main()
