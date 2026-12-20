import unittest
from unittest.mock import MagicMock,patch
from decimal import Decimal
from io import BytesIO
from sql_analytics import compile_query,execute_plan,QueryPlan,query_database
from bulk_import import parse_quotes,import_approved
from supplier_ranking import rank_offers

class SqlTests(unittest.TestCase):
    def test_sql_injection_treated_as_data(self):
        hostile="abc'; DROP TABLE users; --"
        sql,params=compile_query({"dataset":"offers","columns":["supplier","unit_price"],
                                  "filters":[{"column":"supplier","op":"contains","value":hostile}]},"mai")
        self.assertNotIn(hostile,sql)
        self.assertIn(hostile,params)
        self.assertIn("o.user_id=%s",sql)
        self.assertEqual(params[0],"mai")
        self.assertIn("currency",sql)
    def test_identifier_allowlist(self):
        with self.assertRaises(ValueError):
            compile_query({"dataset":"offers","columns":["supplier; DROP TABLE users"]},"mai")
    def test_currency_aggregate(self):
        sql,_=compile_query({"dataset":"purchases","metrics":[{"function":"sum","column":"total"}]},"mai")
        self.assertIn("GROUP BY currency",sql)
    def test_currency_order(self):
        with self.assertRaises(ValueError):
            compile_query({"dataset":"offers","sort_by":"unit_price"},"mai")
        sql,params=compile_query({"dataset":"offers","columns":["supplier","unit_price"],"sort_by":"unit_price",
                                   "filters":[{"column":"currency","value":"EGP"}],"limit":5},"mai")
        self.assertIn("ORDER BY unit_price ASC",sql)
        self.assertEqual(params,("mai","EGP",6))
    def test_read_only_and_limit(self):
        with patch("db.connection") as connection:
            conn=connection.return_value.__enter__.return_value
            conn.execute.return_value.fetchall.return_value=[{"count_rows":7},{"count_rows":8}]
            result=execute_plan({"dataset":"suppliers","metrics":[{"function":"count"}],"limit":1},"mai")
            self.assertEqual(conn.execute.call_args_list[0].args,("SET TRANSACTION READ ONLY",))
            self.assertEqual(conn.execute.call_args_list[1].args,("SET LOCAL statement_timeout = '5000ms'",))
            self.assertEqual(len(result["rows"]),1)
            self.assertTrue(result["more_rows"])
    def test_tool_user_injected(self):
        self.assertNotIn("user_id",query_database.tool_call_schema.model_json_schema()["properties"])

class ImportTests(unittest.TestCase):
    def test_csv(self):
        r=parse_quotes("file.csv",b"supplier,product,unit_price,currency\nA,chair,22.50,egp\n")
        self.assertEqual(r[0]["unit_price"],"22.50")
        self.assertEqual(r[0]["currency"],"EGP")
    def test_invalid_row(self):
        with self.assertRaises(ValueError):
            parse_quotes("file.csv",b"supplier,product,unit_price,currency\nA,chair,-4,EGP\n")
    def test_xlsx(self):
        from openpyxl import Workbook
        wb=Workbook()
        wb.active.append(["supplier","product","unit_price","currency"])
        wb.active.append(["A","Chair",2500,"EGP"])
        b=BytesIO();wb.save(b)
        self.assertEqual(len(parse_quotes("quotes.xlsx",b.getvalue())),1)
    def test_excel_formula(self):
        from openpyxl import Workbook
        wb=Workbook()
        wb.active.append(["supplier","product","unit_price","currency"])
        wb.active.append(["A","Chair","=1+1","EGP"])
        b=BytesIO();wb.save(b)
        with self.assertRaises(ValueError): parse_quotes("quotes.xlsx",b.getvalue())
    def test_idempotent_skip(self):
        rows=parse_quotes("file.csv",b"supplier,product,unit_price,currency\nA,chair,22.50,EGP\n")
        with patch("db.connection") as c:
            conn=c.return_value.__enter__.return_value
            conn.execute.return_value.fetchone.return_value=None
            self.assertEqual(import_approved("mai",rows),(0,1))
            self.assertFalse(any("INSERT INTO public.supplier_offers" in x.args[0] for x in conn.execute.call_args_list))

class RankingTests(unittest.TestCase):
    def test_price_only(self):
        rows=[{"offer_id":1,"currency":"EGP","product":"chair","price":100},
              {"offer_id":2,"currency":"EGP","product":"chair","price":90}]
        self.assertEqual(rank_offers(rows,{"price":100,"quality":0,"warranty":0,"delivery":0})[0]["offer_id"],2)
    def test_missing_quality(self):
        rows=[{"offer_id":1,"currency":"EGP","product":"chair","price":100,"quality":None},
              {"offer_id":2,"currency":"EGP","product":"chair","price":90,"quality":5}]
        with self.assertRaises(ValueError): rank_offers(rows,{"price":40,"quality":60,"warranty":0,"delivery":0})
    def test_currency_separation(self):
        rows=[{"offer_id":1,"currency":"EGP","product":"chair","price":100},
              {"offer_id":2,"currency":"USD","product":"chair","price":90}]
        with self.assertRaises(ValueError): rank_offers(rows,{"price":100,"quality":0,"warranty":0,"delivery":0})
