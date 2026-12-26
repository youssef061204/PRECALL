-- Real facts checked by hand on 25 Dec 2026. If one breaks, a join or a name did.
with coolant as (select count(*) as n from {{ ref('complaints') }} join {{ ref('complaint_vehicles') }} using (odi)
  where vehicle_id = 'FORD|ESCAPE|2017' and text ilike '%coolant%'),
total as (select complaints as n from {{ ref('vehicles') }} where vehicle_id = 'FORD|ESCAPE|2017'),
recalls as (select count(distinct action) as n from {{ ref('actions') }} where kind = 'recall' and vehicle_id = 'FORD|ESCAPE|2017')
select 'coolant' as fact, n from coolant where n < 1540
union all select 'total', n from total where n < 2730
union all select 'recalls', n from recalls where n < 4
