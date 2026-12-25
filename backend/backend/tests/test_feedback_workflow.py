import unittest
from apps.feedback.workflow import can_review, can_feature, complaint_transition

class FeedbackWorkflowTests(unittest.TestCase):
    def test_review_only_registered_owner_finished(self):
        for state in ['under_review','processing','finished','canceled']:
            self.assertEqual(can_review(state,1,1),state=='finished')
            self.assertFalse(can_review(state,1,2))
            self.assertFalse(can_review(state,None,None))
    def test_feature_only_published(self):
        for state in ['pending','published','hidden']:
            self.assertTrue(can_feature(state,False))
            self.assertEqual(can_feature(state,True),state=='published')
    def test_complaint_transitions(self):
        allowed={('under_review','in_progress'),('under_review','resolved'),('in_progress','resolved')}
        for a in ['under_review','in_progress','resolved']:
            for b in ['under_review','in_progress','resolved']:
                self.assertEqual(complaint_transition(a,b),(a,b) in allowed)
