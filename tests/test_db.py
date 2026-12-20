import unittest
from unittest.mock import patch, MagicMock
from db import connection, connection_settings, DatabaseUnavailable

class DbTests(unittest.TestCase):
    @patch("db.database_url", return_value="postgresql://procure_app:abc%40def@localhost:5432/procurement")
    def test_local_settings(self,_):
        settings=connection_settings()
        self.assertEqual(settings["password"],"abc@def")
        self.assertEqual(settings["host"],"localhost")
        self.assertEqual(settings["database"],"procurement")

    @patch("db.database_url",return_value="postgresql://u:p@example.com/procurement")
    def test_remote_database_is_rejected(self,_):
        with self.assertRaises(DatabaseUnavailable):
            connection_settings()

    @patch("db.connection_settings",return_value={"host":"localhost"})
    @patch("db.pg.connect")
    def test_parameterized_query_and_commit(self,connect,_):
        mock_conn=connect.return_value
        cursor=mock_conn.cursor.return_value
        cursor.description=[("product",),("unit_price",)]
        cursor.fetchall.return_value=[("Chair",2500)]
        with connection() as conn:
            rows=conn.execute("SELECT product, unit_price FROM offers WHERE id=%s",(1,)).fetchall()
        self.assertEqual(rows,[{"product":"Chair","unit_price":2500}])
        cursor.execute.assert_called_once_with("SELECT product, unit_price FROM offers WHERE id=%s",(1,))
        mock_conn.commit.assert_called_once()
        mock_conn.close.assert_called_once()

    @patch("db.connection_settings",return_value={"host":"localhost"})
    @patch("db.pg.connect")
    def test_failed_transaction_rolls_back(self,connect,_):
        mock_conn=connect.return_value
        with self.assertRaises(ValueError):
            with connection():
                raise ValueError("abort")
        mock_conn.rollback.assert_called_once()
        mock_conn.commit.assert_not_called()
        mock_conn.close.assert_called_once()

if __name__=="__main__":
    unittest.main()
