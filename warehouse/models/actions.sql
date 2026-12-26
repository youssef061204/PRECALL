-- Everything the forecast tries to foresee, per vehicle and component group.
-- "government" is an investigation, or a recall NHTSA pushed for. Audit queries (AQ) are left out:
-- they look into companies (reporting rules, rental firms, dealers), not into a fault on a car.
select distinct 'recall' as kind, campaign as action, {{ vehicle_id('make', 'model', 'year') }} as vehicle_id,
  {{ component_group('component') }} as component_group, received as date, coalesce(influenced_by = 'ODI', false) as government
from {{ clean('recalls') }} where type = 'V' and year is not null and received is not null
union all
select distinct 'investigation', action, {{ vehicle_id('make', 'model', 'year') }},
  {{ component_group('component') }}, opened, true
from {{ clean('investigations') }}
where left(action, 2) in ('PE', 'EA', 'DP', 'RQ') and year is not null and opened is not null
