with n as (select vehicle_id, count(*) as complaints from {{ ref('complaint_vehicles') }} group by 1),
r as (select vehicle_id, count(distinct action) as recalls from {{ ref('actions') }} where kind = 'recall' group by 1),
b as (select vehicle_id, count(*) as bulletins from {{ ref('bulletin_vehicles') }} group by 1)
select n.vehicle_id, split_part(vehicle_id, '|', 1) as make, split_part(vehicle_id, '|', 2) as model,
  split_part(vehicle_id, '|', 3)::int as year, complaints,
  coalesce(recalls, 0) as recalls, coalesce(bulletins, 0) as bulletins
from n left join r using (vehicle_id) left join b using (vehicle_id)
