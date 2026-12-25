PENDING, PUBLISHED, HIDDEN = 'pending', 'published', 'hidden'
REVIEW_STATES = [(PENDING, 'Pending moderation'), (PUBLISHED, 'Published'), (HIDDEN, 'Hidden')]
UNDER_REVIEW, IN_PROGRESS, RESOLVED = 'under_review', 'in_progress', 'resolved'
COMPLAINT_STATES = [(UNDER_REVIEW, 'Under Review'), (IN_PROGRESS, 'In Progress'), (RESOLVED, 'Resolved')]

def complaint_transition(current, target):
    return target in {UNDER_REVIEW: {IN_PROGRESS, RESOLVED}, IN_PROGRESS: {RESOLVED}, RESOLVED: set()}.get(current, set())

def can_feature(status, featured):
    return not featured or status == PUBLISHED

def can_review(booking_status, owner_id, actor_id):
    return booking_status == 'finished' and owner_id is not None and owner_id == actor_id
