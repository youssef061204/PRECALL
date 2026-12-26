select campaign, min(received) as received, any_value(mfr) as mfr, any_value(influenced_by) as influenced_by,
  max(affected) as affected, any_value(defect) as defect, any_value(consequence) as consequence,
  any_value(remedy) as remedy, bool_or(do_not_drive) as do_not_drive, bool_or(park_outside) as park_outside
from {{ clean('recalls') }} where type = 'V' group by campaign
