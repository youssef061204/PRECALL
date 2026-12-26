{# NHTSA renamed its components over the years ("ENGINE AND ENGINE COOLING" became
   "ENGINE"). These groups are the coarsest level that stays the same throughout. #}
{% macro component_group(c) %}
case
{%- for prefix, name in [
  ('SERVICE BRAKE','brakes'), ('PARKING BRAKE','parking brake'), ('ENGINE','engine'), ('FUEL','fuel'),
  ('HYBRID','fuel'), ('AIR BAG','airbags'), ('ELECTRICAL','electrical'), ('POWER TRAIN','transmission'),
  ('STEERING','steering'), ('SUSPENSION','suspension'), ('VEHICLE SPEED','speed control'),
  ('SEAT BELT','seat belts'), ('SEATS','seats'), ('STRUCTURE','body'), ('EXTERIOR LIGHT','lights'),
  ('INTERIOR LIGHT','lights'), ('VISIBILITY','visibility'), ('TIRES','wheels'), ('WHEELS','wheels'),
  ('LATCHES','latches'), ('ELECTRONIC STAB','stability control'), ('TRACTION','stability control'),
  ('FORWARD COLL','driver assistance'), ('LANE DEP','driver assistance'), ('BACK OVER','driver assistance')] %}
  when starts_with({{ c }}, '{{ prefix }}') then '{{ name }}'
{%- endfor %}
  else 'other' end
{% endmacro %}

{% macro make_name(c) %}case {{ c }} when 'MERCEDES BENZ' then 'MERCEDES-BENZ' else {{ c }} end{% endmacro %}
{% macro vehicle_id(make, model, year) %}{{ make_name(make) }} || '|' || {{ model }} || '|' || {{ year }}{% endmacro %}
{% macro clean(kind) %}read_parquet('{{ env_var("PRECALL_DATA", "../data") }}/clean/{{ kind }}/*.parquet', union_by_name=true){% endmacro %}
