import unittest
from apps.bookings.workflow import can_add_assignment, assignment_display_source, STATUSES

class AssignmentWorkflowTests(unittest.TestCase):
    def test_only_open_bookings_accept_assignments(self):
        for status,_ in STATUSES:
            self.assertEqual(can_add_assignment(status),status in ('under_review','processing'))
        self.assertFalse(can_add_assignment('unknown'))
    def test_finished_displays_completion_snapshot(self):
        for status,_ in STATUSES:
            self.assertEqual(assignment_display_source(status),'completion' if status=='finished' else 'active')
