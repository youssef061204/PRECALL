select bulletin, min(added) as added, min(issued) as issued, any_value(document) as document, any_value(type) as type,
  list_sort(list(distinct {{ component_group('component') }})) as groups, any_value(summary) as summary
from {{ clean('bulletins') }} group by bulletin
