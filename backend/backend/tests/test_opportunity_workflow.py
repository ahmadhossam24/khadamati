import unittest
from datetime import datetime,timedelta,timezone
from apps.opportunities.workflow import is_available,request_transition,application_transition

class OpportunityWorkflowTests(unittest.TestCase):
    def test_publication_window(self):
        now=datetime(2026,1,1,tzinfo=timezone.utc)
        self.assertTrue(is_available('published',now,None,now))
        self.assertFalse(is_available('draft',now,None,now))
        self.assertFalse(is_available('inactive',now,None,now))
        self.assertFalse(is_available('published',now+timedelta(seconds=1),None,now))
        self.assertFalse(is_available('published',now-timedelta(seconds=1),now,now))
    def test_request_review(self):
        self.assertTrue(request_transition('pending','approved'))
        self.assertTrue(request_transition('pending','rejected'))
        self.assertFalse(request_transition('approved','rejected'))
    def test_application_lifecycle(self):
        self.assertTrue(application_transition('pending','reviewed'))
        self.assertTrue(application_transition('reviewed','accepted'))
        self.assertFalse(application_transition('accepted','pending'))
