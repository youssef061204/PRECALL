-- Every complaint that names a known vehicle must survive to the final table.
select v.odi from {{ ref('complaint_vehicles') }} v left join {{ ref('complaints') }} c using (odi) where c.odi is null
union all
select c.odi from {{ ref('complaints') }} c left join {{ ref('complaint_vehicles') }} v using (odi) where v.odi is null
