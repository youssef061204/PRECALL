select campaign, min(received) as received, min(mfr) as mfr, min(influenced_by) as influenced_by,
  max(affected) as affected, min(defect) as defect, min(consequence) as consequence,
  min(remedy) as remedy, bool_or(do_not_drive) as do_not_drive, bool_or(park_outside) as park_outside
from {{ clean('recalls') }} where type = 'V' group by campaign
