select distinct bulletin, {{ vehicle_id('make', 'model', 'year') }} as vehicle_id
from {{ clean('bulletins') }} where make is not null and model is not null and year is not null
