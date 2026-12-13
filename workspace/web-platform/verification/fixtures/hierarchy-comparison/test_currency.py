"""Identical acceptance oracle in all four isolated future copies; NOT RUN."""
import unittest

from currency import format_krw

__test__ = False  # Not a platform regression test; run explicitly inside future fixtures.


class CurrencyAcceptance(unittest.TestCase):
    def test_exact_signed_integers(self):
        self.assertEqual(format_krw(0),'₩0')
        self.assertEqual(format_krw(1234567),'₩1,234,567')
        self.assertEqual(format_krw(-1234),'-₩1,234')
        self.assertEqual(format_krw(9007199254740993),'₩9,007,199,254,740,993')

    def test_invalid_types_are_rejected(self):
        for value in (True,False,None,1.5,'1000',[],{}):
            with self.subTest(value=value), self.assertRaises(TypeError):
                format_krw(value)


if __name__=='__main__':
    unittest.main()
