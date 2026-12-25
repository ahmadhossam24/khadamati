REQUEST_STATES = [('pending','Pending'),('approved','Approved'),('rejected','Rejected')]
APPLICATION_STATES = [('pending','Pending'),('reviewed','Reviewed'),('accepted','Accepted'),('rejected','Rejected')]
AD_STATES = [('draft','Draft'),('published','Published'),('inactive','Inactive')]
APPLICATION_TYPES = [('work','Work'),('train','Train')]

def request_transition(current,target):
    return current=='pending' and target in ('approved','rejected')

def application_transition(current,target):
    return (current=='pending' and target in ('reviewed','accepted','rejected')) or (current=='reviewed' and target in ('accepted','rejected'))

def is_available(status,starts_at,ends_at,now):
    return status=='published' and starts_at<=now and (ends_at is None or now<ends_at)
