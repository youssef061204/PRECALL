select action, left(action, 2) as stage, min(opened) as opened, max(closed) as closed,
  min(subject) as subject, min(summary) as summary, max(campaign) as campaign
from {{ clean('investigations') }} group by action
