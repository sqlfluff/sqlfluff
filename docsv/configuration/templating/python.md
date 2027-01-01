# Python templater

Uses native Python f-strings. As described in
[Generic Templating](generic), an example usage would look be
configured as follows:

If passed the following *.sql* file:

```sql
SELECT * FROM {tbl_name}
```

...and the following configuration in *.sqlfluff* in the same directory:

```ini
[sqlfluff]
templater = python

[sqlfluff:templater:python:context]
tbl_name = my_table
```

...then before parsing, the sql will be transformed to:

```sql
SELECT * FROM my_table
```

## Complex Python Variable Templating

[Python string formatting](https://docs.python.org/3/library/string.html#format-string-syntax) supports accessing object attributes
via dot notation (e.g. `{foo.bar}`).  However, since we cannot create Python
objects within configuration files, we need a workaround in order to provide
dummy values to render templates containing these values.  The SQLFluff
python templater will interpret any variable containing a "." as a
dictionary lookup on the *magic* fixed context key `sqlfluff`.

```sql
-- this SQL
SELECT * FROM {foo.bar}

-- becomes this
SELECT * FROM {sqlfluff["foo.bar"]}
```

..which can be populated using the following configuration:

```ini
[sqlfluff:templater:python:context]
sqlfluff = {"foo.bar": "abc"}
```

## Default value for missing fields

To render missing fields with a shared placeholder, set `default_value`
outside the context section. For example:

```ini
[sqlfluff:templater:python]
default_value = 0

[sqlfluff:templater:python:context]
min_age = 18
```

`SELECT {min_age}, {max_age}` renders as `SELECT 18, 0`. Explicit values
take precedence. The default also applies to missing dotted names and
takes precedence over the field name used by `ignore = templating`.
Choose a value compatible with the field's format specification. Leave
the setting unset to keep the usual missing-variable checks.
