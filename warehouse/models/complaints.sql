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
    min(text) as text, max(text) as other
  from {{ clean('complaints') }} where prod_type = 'V' group by odi),
-- Few complaints carry more than one text, so only those are joined up. Doing it for all is slow.
several as (
  select odi, string_agg(distinct text, ' / ' order by text) as text from {{ clean('complaints') }}
  where prod_type = 'V' and odi in (select odi from one where text <> other) group by odi),
merged as (
  select one.* exclude (text, other), coalesce(several.text, one.text) as text from one left join several using (odi))
select merged.*,
  crash or fire or injured > 0 or deaths > 0 as severe,
  -- Copy-paste campaigns share this key, so they can be counted once.
  case when length(regexp_replace(lower(text), '[^a-z]', '', 'g')) >= 60
       then md5(left(regexp_replace(lower(text), '[^a-z]', '', 'g'), 200)) else odi end as text_key
from merged where odi in (select odi from {{ ref('complaint_vehicles') }})
