# SQLite demo only. MySQL accepts Decimal natively.
import decimal
import sqlite3
sqlite3.register_adapter(decimal.Decimal, str)
