import unittest
from decimal import Decimal
from validation import validate, money, positive_int

class ValidationTests(unittest.TestCase):
    def test_offer(self):
        actual = validate("propose_offer",{"supplier":" Demo Supplier ","product":"Chair",
            "unit_price":1250.25,"currency":"egp","source":"User-provided quote"})
        self.assertEqual(actual["supplier"],"Demo Supplier")
        self.assertEqual(actual["currency"],"EGP")
        self.assertEqual(actual["unit_price"],"1250.25")

    def test_invalid_prices(self):
        for value in [0,-1,"NaN","Infinity","1.001","abc",True]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                money(value)

    def test_exact_arithmetic(self):
        self.assertEqual(money("10.05")*3,Decimal("30.15"))

    def test_purchase(self):
        self.assertEqual(validate("propose_purchase",{"offer_id":1,"quantity":20}),{"offer_id":1,"quantity":20})

    def test_invalid_quantity(self):
        for value in [0,-1,2.5,True,"5"]:
            with self.subTest(value=value),self.assertRaises(ValueError):
                positive_int(value,"quantity")

    def test_unknown_currency(self):
        with self.assertRaises(ValueError):
            validate("propose_offer",{"supplier":"s","product":"p","unit_price":1,"currency":"ZZZ","source":"test"})

    def test_preference(self):
        self.assertEqual(validate("propose_preference",{"key":" Warranty ","value":"2 years"}),{"key":"warranty","value":"2 years"})

if __name__ == "__main__":
    unittest.main()
