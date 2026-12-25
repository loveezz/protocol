"""Проверки опубликованного формата пакета в изолированных папках."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


class StarterTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.env = dict(os.environ, DATABASE_URL="sqlite:///test.db", PYTHONDONTWRITEBYTECODE="1")
        self.env.pop("PYTHONPATH", None)

    def python(self, *args, success=True):
        result = subprocess.run([sys.executable, *args], cwd=self.root, env=self.env, capture_output=True)
        self.assertEqual(result.returncode == 0, success, result.stdout + result.stderr)

    def init(self, *args, success=True):
        self.python("-m", "loveezz_protocol", "init", *args, success=success)

    def test_existing_files(self):
        main = self.root / "main.py"
        main.write_text("# existing", encoding="utf-8")
        self.init(success=False)
        self.assertEqual(list(self.root.iterdir()), [main])
        self.assertEqual(main.read_text(encoding="utf-8"), "# existing")

    def test_empty(self):
        env = self.root / ".env"
        env.write_text("KEEP=1", encoding="utf-8")
        self.init("--empty")
        self.assertEqual(env.read_text(encoding="utf-8"), "KEEP=1")
        self.assertTrue((self.root / ".gitignore").exists())
        self.assertTrue((self.root / "migrations/versions").is_dir())
        self.python(
            "-c",
            "import main; assert not main.app.openapi()['paths']; assert not main.Base.metadata.tables",
        )
        self.init(success=False)

    def test_editable_models(self):
        self.init()
        self.assertTrue((self.root / ".env").exists())
        for path in self.root.glob("*.py"):
            self.assertNotIn("loveezz_protocol", path.read_text(encoding="utf-8"))
        self.python(
            "-c",
            """
from main import app, engine, Base
from database import SessionLocal
from routes import get_orders
assert '/orders' in app.openapi()['paths']
Base.metadata.create_all(engine)
with SessionLocal() as db:
    assert get_orders(db) == []
with engine.begin() as conn:
    conn.exec_driver_sql('CREATE TABLE unrelated (id INTEGER PRIMARY KEY)')
""",
        )
        models = self.root / "models.py"
        source = models.read_text(encoding="utf-8")
        models.write_text(source + "\n    note = Column(String(40))\n", encoding="utf-8")
        self.python("-m", "alembic", "revision", "--autogenerate", "-m", "add note")
        self.python("-m", "alembic", "upgrade", "head")
        self.python(
            "-c",
            """
from database import engine
from sqlalchemy import inspect
inspector = inspect(engine)
assert 'note' in [c['name'] for c in inspector.get_columns('orders')]
assert inspector.has_table('unrelated')
""",
        )
        for filename, marker in [
            ("models.py", "class Customer("),
            ("schemas.py", "class OrderSchema("),
            ("routes.py", "@router.get("),
        ]:
            path = self.root / filename
            path.write_text(path.read_text(encoding="utf-8").split(marker)[0], encoding="utf-8")
        self.python(
            "-c",
            """
from main import app, engine
from sqlalchemy import inspect
assert '/orders' not in app.openapi()['paths']
assert inspect(engine).has_table('orders')
""",
        )
        self.python(
            "-m",
            "alembic",
            "-x",
            "drop=customers,orders",
            "revision",
            "--autogenerate",
            "-m",
            "remove sample",
        )
        script = next((self.root / "migrations/versions").glob("*remove_sample.py")).read_text(
            encoding="utf-8"
        )
        self.assertLess(script.index("drop_table('orders')"), script.index("drop_table('customers')"))
        self.python("-m", "alembic", "upgrade", "head")
        self.python(
            "-c",
            """
from database import engine
from sqlalchemy import inspect
tables = set(inspect(engine).get_table_names())
assert 'orders' not in tables and 'customers' not in tables
assert 'unrelated' in tables
""",
        )
        self.python("-m", "alembic", "downgrade", "-1")
        self.python(
            "-c",
            """
from database import engine
from sqlalchemy import inspect
assert {'orders', 'customers', 'unrelated'} <= set(inspect(engine).get_table_names())
""",
        )


if __name__ == "__main__":
    unittest.main()
