-- One row per complaint. The source repeats a complaint once per component and product.
with one as (
  select odi,
    min(received) as received, min(added) as added, min(fail_date) as fail_date,
    bool_or(crash) as crash, bool_or(fire) as fire,
    max(coalesce(injured, 0)) as injured, max(coalesce(deaths, 0)) as deaths,
    max(miles) filter (miles between 1 and 999999) as miles,
    max(state) as state,
    list_sort(list(distinct {{ component_group('component') }})) as groups,
    list_sort(list(distinct component) filter (component is not null)) as components,
    string_agg(distinct text, ' / ' order by text) as text
  from {{ clean('complaints') }} where prod_type = 'V' group by odi)
select one.*,
  crash or fire or injured > 0 or deaths > 0 as severe,
  -- Copy-paste campaigns share this key, so they can be counted once.
  case when length(regexp_replace(lower(text), '[^a-z]', '', 'g')) >= 60
       then md5(left(regexp_replace(lower(text), '[^a-z]', '', 'g'), 200)) else odi end as text_key
from one where odi in (select odi from {{ ref('complaint_vehicles') }})
