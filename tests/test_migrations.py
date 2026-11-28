import tempfile
import unittest
from pathlib import Path

from gss.database import Database
from gss.migrations import migrate


class SQLiteMigrationTests(unittest.TestCase):
    def test_schema_migrations_are_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Database(path=str(Path(tmp) / "migration-test.sqlite3"))
            first = migrate(db)
            second = migrate(db)
            self.assertEqual(first, second)
            self.assertEqual(len(first), 4)
            with db.connect() as connection:
                count = connection.execute("SELECT COUNT(*) FROM schema_migrations").fetchone()[0]
                self.assertEqual(count, 4)


if __name__ == "__main__":
    unittest.main()
