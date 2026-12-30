"""Relational storage for synthetic classification results; no message bodies."""
from sqlalchemy import Boolean, Column, MetaData, String, Table, select

metadata = MetaData()
classifications = Table(
    'ticket_classifications', metadata,
    Column('ticket_id', String(100), primary_key=True),
    Column('category', String(32), nullable=False),
    Column('priority', String(16), nullable=False),
    Column('queue', String(32), nullable=False),
    Column('requires_human_review', Boolean, nullable=False),
    Column('reason', String(200), nullable=False),
)


def save_classification(engine, result):
    """Insert a classification; duplicate IDs raise IntegrityError."""
    with engine.begin() as connection:
        connection.execute(classifications.insert().values(**result))


def get_classification(engine, ticket_id):
    with engine.connect() as connection:
        row = connection.execute(select(classifications).where(
            classifications.c.ticket_id == ticket_id)).mappings().one_or_none()
        return dict(row) if row is not None else None
