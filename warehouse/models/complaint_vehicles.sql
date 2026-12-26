-- A complaint can name several products. Keep every real vehicle it names.
select distinct odi, {{ vehicle_id('make', 'model', 'year') }} as vehicle_id
from {{ clean('complaints') }}
where prod_type = 'V' and make is not null and model is not null
  and make <> 'UNKNOWN' and model <> 'UNKNOWN' and year between 1960 and 2030
