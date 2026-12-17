# Pure business rules, also tested without Django.
UNDER_REVIEW = 'under_review'
PROCESSING = 'processing'
FINISHED = 'finished'
CANCELED = 'canceled'
STATUSES = ((UNDER_REVIEW, 'Under Review'), (PROCESSING, 'Processing'),
            (FINISHED, 'Finished'), (CANCELED, 'Canceled'))
TRANSITIONS = {UNDER_REVIEW: {PROCESSING, CANCELED}, PROCESSING: {FINISHED, CANCELED},
               FINISHED: set(), CANCELED: set()}

def allowed_transition(current, target, *, manager=False):
    if manager:
        return target in TRANSITIONS.get(current, set())
    return current == UNDER_REVIEW and target == CANCELED

def can_add_assignment(status):
    return status in (UNDER_REVIEW, PROCESSING)

def assignment_display_source(status):
    return 'completion' if status == FINISHED else 'active'
