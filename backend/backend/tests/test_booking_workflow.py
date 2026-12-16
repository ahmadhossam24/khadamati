import unittest
from apps.bookings.workflow import allowed_transition, STATUSES

class BookingWorkflowTests(unittest.TestCase):
    def test_manager_matrix(self):
        expected = {('under_review','processing'),('under_review','canceled'),('processing','finished'),('processing','canceled')}
        for a,_ in STATUSES:
            for b,_ in STATUSES:
                with self.subTest(a=a,b=b): self.assertEqual(allowed_transition(a,b,manager=True),(a,b) in expected)
    def test_customer_matrix(self):
        for a,_ in STATUSES:
            for b,_ in STATUSES:
                with self.subTest(a=a,b=b): self.assertEqual(allowed_transition(a,b),a=='under_review' and b=='canceled')
    def test_unknown_status(self):
        self.assertFalse(allowed_transition('unknown','finished',manager=True))
        self.assertFalse(allowed_transition('under_review','unknown',manager=True))
