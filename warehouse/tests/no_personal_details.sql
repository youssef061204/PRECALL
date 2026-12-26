select odi from {{ ref('complaints') }}
where regexp_matches(text, '[[:alnum:]._%+-]+@[[:alnum:]-]+[.][[:alpha:]]{2,}')
   or regexp_matches(text, '(^|[^[:digit:]])[[:digit:]]{3}[-. ][[:digit:]]{3}[-. ][[:digit:]]{4}($|[^[:digit:]])')
