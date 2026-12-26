select action, left(action, 2) as stage, min(opened) as opened, max(closed) as closed,
  any_value(subject) as subject, any_value(summary) as summary, max(campaign) as campaign
from {{ clean('investigations') }} group by action
