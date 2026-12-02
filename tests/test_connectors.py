import unittest
from unittest.mock import patch, MagicMock
from fastapi import HTTPException
from app import connectors

class ConnectorTests(unittest.TestCase):
    def setUp(self):
        self.row={"id":1,"enabled":True,"revision":2}
    def test_default(self):
        self.assertIs(connectors.select_connector(self.row),connectors.postgres_adapter)
    def test_disabled(self):
        with self.assertRaises(HTTPException) as e:
            connectors.select_connector(dict(self.row,enabled=False))
        self.assertEqual(e.exception.status_code,409)
    def test_unknown(self):
        with self.assertRaises(HTTPException) as e:
            connectors.select_connector(dict(self.row,connection_type="https"))
        self.assertEqual(e.exception.status_code,503)
    def test_dispatch(self):
        with patch.object(connectors,"engine"),patch.object(connectors,"get_row",return_value=self.row),patch.object(connectors.postgres_adapter,"ivrs",return_value={"menus":[]}) as op:
            self.assertEqual(connectors.ivrs(self.row,"domain"),{"menus":[]})
            op.assert_called_once_with(self.row,"domain")
    def test_stale(self):
        with patch.object(connectors,"engine"),patch.object(connectors,"get_row",return_value=dict(self.row,revision=3)),patch.object(connectors.postgres_adapter,"customers",return_value=[]):
            with self.assertRaises(HTTPException) as e:
                connectors.customers(self.row)
            self.assertEqual(e.exception.status_code,409)
    def test_disabled_during_request(self):
        with patch.object(connectors,"engine"),patch.object(connectors,"get_row",return_value=dict(self.row,enabled=False)),patch.object(connectors.postgres_adapter,"customers",return_value=[]):
            with self.assertRaises(HTTPException):
                connectors.customers(self.row)
if __name__=="__main__": unittest.main()
