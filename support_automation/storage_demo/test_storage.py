"""Database contract tests; SQLite execution plus PostgreSQL SQL compilation.

Run from the repository root after installing SQLAlchemy>=2,<3:
python -m unittest discover -s support_automation/storage_demo -v
This is a schema prototype, not a live PostgreSQL integration.
"""
import unittest

from sqlalchemy import Boolean, Column, MetaData, String, Table, create_engine, select
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable


def classification_table(metadata):
    return Table(
        "ticket_classifications", metadata,
        Column("ticket_id", String(100), primary_key=True),
        Column("category", String(32), nullable=False),
        Column("priority", String(16), nullable=False),
        Column("queue", String(32), nullable=False),
        Column("requires_human_review", Boolean, nullable=False),
        Column("reason", String(200), nullable=False),
    )


class StorageContractTests(unittest.TestCase):
    def test_postgresql_schema_compiles(self):
        ddl = str(CreateTable(classification_table(MetaData())).compile(
            dialect=postgresql.dialect()))
        self.assertIn("PRIMARY KEY (ticket_id)", ddl)
        self.assertIn("requires_human_review BOOLEAN NOT NULL", ddl)
        self.assertNotIn("message", ddl)

    def test_classification_round_trip(self):
        metadata = MetaData()
        table = classification_table(metadata)
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        metadata.create_all(engine)
        payload = dict(ticket_id="T-1", category="payment", priority="normal",
                       queue="payments", requires_human_review=False,
                       reason="One category matched: payment.")
        with engine.begin() as connection:
            connection.execute(table.insert().values(**payload))
            result = connection.execute(select(table).where(
                table.c.ticket_id == "T-1")).mappings().one()
            self.assertEqual(dict(result), payload)


if __name__ == "__main__":
    unittest.main()
