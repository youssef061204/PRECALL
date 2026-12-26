select bulletin, min(added) as added, min(issued) as issued, min(document) as document, min(type) as type,
  list_sort(list(distinct {{ component_group('component') }})) as groups, min(summary) as summary
from {{ clean('bulletins') }} group by bulletin
