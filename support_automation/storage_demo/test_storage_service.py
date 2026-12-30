import unittest
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from storage import metadata, save_classification, get_classification

class StorageTests(unittest.TestCase):
    def setUp(self):
        self.engine = create_engine('sqlite://')
        self.addCleanup(self.engine.dispose)
        metadata.create_all(self.engine)
        self.result = dict(ticket_id='T-1', category='payment', priority='normal',
                           queue='payments', requires_human_review=False, reason='Synthetic')

    def test_round_trip(self):
        save_classification(self.engine, self.result)
        self.assertEqual(get_classification(self.engine, 'T-1'), self.result)

    def test_missing(self):
        self.assertIsNone(get_classification(self.engine, 'missing'))

    def test_duplicate_preserves_original(self):
        save_classification(self.engine, self.result)
        with self.assertRaises(IntegrityError):
            save_classification(self.engine, dict(self.result, reason='Changed'))
        self.assertEqual(get_classification(self.engine, 'T-1'), self.result)
