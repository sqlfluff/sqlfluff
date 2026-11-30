# Contributing dialect changes

One of the best ways that SQLFluff users can improve SQLFluff for themselves
and others is in contributing dialect changes.

Users will likely know their syntax much better than the regular maintainers
and will have access to an instance of that SQL dialect to confirm changes are
valid SQL in that dialect.

If you can fix your own issues then that's often the quickest way of unblocking
any issues preventing you from using SQLFluff! The maintainers are all
volunteers doing this in our spare time and (like you all I'm sure!), we
only have so much time to work on this.

## How SQLFluff reads (or parses) SQL

SQLFluff has a lexer and parser which is built in a very modular fashion that
is easy to read, understand, and expand on without any core programming skills
or deep knowledge of Python or how SQLFluff operates. For more information see
the [Architecture Documentation](architecture), but will cover that
briefly here to give you enough to start contributing.

We also have a robust Continuous Integration pipeline in GitHub where you can
gain confidence your changes are correct and will not break other SQLFluff
users, even before a regular maintainer reviews the code.

SQLFluff defines the syntax it will used in dialect files (more on this later).
If you look at the [dialect_ansi.py](https://github.com/sqlfluff/sqlfluff/blob/main/src/sqlfluff/dialects/dialect_ansi.py) file you will see it has syntax like
this:

```python
class SelectClauseSegment(BaseSegment):
    """A group of elements in a select target statement."""

    type = "select_clause"
    match_grammar: Matchable = Sequence(
        "SELECT",
        Ref("SelectClauseModifierSegment", optional=True),
        Indent,
        Delimited(
            Ref("SelectClauseElementSegment"),
            allow_trailing=True,
        ),
        Dedent,
        terminators=[Ref("SelectClauseTerminatorGrammar")],
        parse_mode=ParseMode.GREEDY_ONCE_STARTED,
    )
```

This says the `SelectClauseSegment` starts with `SELECT`, contains a
delimited list of select elements, and ends when it encounters a `FROM`,
`WHERE`, `ORDER BY`...etc. clause (the terminators).

The `match_grammar` is what is used to match and parse the statement. The
`terminators` tell the parser where this segment ends: parsing can be quite
intensive and complicated as the parser tries various combinations of classes
and segments to match the SQL, so knowing where a segment stops (here at the
start of the next clause, such as `FROM` or `WHERE`) helps it match efficiently.
The `parse_mode` of `ParseMode.GREEDY_ONCE_STARTED` tells the parser to greedily
claim everything up to a terminator once it has matched the start of the
segment, which lets any unexpected content surface as an `unparsable` section
rather than silently failing the whole match.

Here's another statement, which uses a plain `match_grammar` with no
terminators or greedy parse mode, because it is short and unambiguous:

```python
class JoinOnConditionSegment(BaseSegment):
    """The `ON` condition within a `JOIN` clause."""
    type = "join_on_condition"
    match_grammar = Sequence(
        "ON",
        Indent,
        OptionallyBracketed(Ref("ExpressionSegment")),
        Dedent,
    )
```

You may have noticed that a segment can refer to another segment, and that is
a good way of splitting up a complex SQL expression into its component parts
to manage and handle them separately.

## Segment grammar options

There are a number of options when creating SQL grammar including:

| Grammar | Used For | Example |
|---------|----------|---------|
| `"KEYWORD"` | Having a raw SQL keyword | `"SELECT"` |
| `Sequence()` | Having a known sequence of Keywords or Segments | `Sequence("SELECT", Ref("SelectClauseElementSegment"), "FROM"...)` |
| `AnyNumberOf()` | Choose from a set of options which may be repeated | `"SELECT", AnyNumberOf(Ref("WildcardExpressionSegment"), Ref("ColumnReferenceSegment")...)...` |
| `OneOf()` | A more restrictive from a set of `AnyNumberOf` limited to just one option | `OneOf("INNER","OUTER","FULL"), "JOIN"` |
| `Delimited()` | Used for lists (e.g. comma-delimited - which is the default) | `"SELECT", Delimited("SelectClauseElementSegment"), "FROM"...` |
| `Bracketed()` | Used for bracketed options - like function parameters | `Ref("FunctionNameSegment"), Bracketed(Ref("FunctionContentsGrammar")` |

Some of the keywords have extra params you can give them, the most commonly
used will be `optional=True`. This allows you to further define the
make up of a SQL statement. Here's the `DeleteStatementSegment`
definition:

```python
match_grammar = Sequence(
    "DELETE",
    Ref("FromClauseSegment"),
    Ref("WhereClauseSegment", optional=True),
)
```

You can see the `WHERE` clause is optional (many's a head has been
shaken because of deletes without `WHERE` clauses I'm sure, but
that's what SQL syntax allows!).

Using these Grammar options, it's possible to build up complex structures
to define SQL syntax.

## Segments and Grammars

A Segment is a piece of the syntax which defines a `type` (which can
be useful to reference later in rules or parse trees). This can be through
one of the functions that creates a Segment (e.g. `TypedParser`,
`SegmentGenerator`...etc.) or through a class.

A Grammar is a section of syntax that can be used in a Segment. Typically
these are created to avoid repeating the same code in multiple places.
Think of a Grammar as an alias for a piece of syntax to avoid you having
to type out the same code again and again and again.

The other good thing about Grammars is it allows other dialects to override
a specific part of a Segment without having to redefine the whole thing just
to tweak one small part. For example ansi defines this:

```python
NotOperatorGrammar=StringParser("NOT", KeywordSegment, type="keyword")
```

whereas mysql overrides this to:

```python
NotOperatorGrammar=OneOf(
    StringParser("NOT", KeywordSegment, type="keyword"),
    StringParser("!", CodeSegment, name="not_operator", type="not_operator"),
),
```

This allows MySQL to use `!` in all the places that `NOT` was used
(providing they use `NotOperatorGrammar` rather than hardcode the
`NOT` keyword of course). This makes it much easier to customise
syntax to a particular dialect without having to copy and paste (and
maintain) nearly identical code multiple times just to add the extra
`!` syntax that MySQL supports to mean `NOT`.

## Dialects

A lot of SQL is the same no matter which particular type of SQL you are
using. The basic `SELECT.. FROM... WHERE` statement is common to them
all. However lots of different SQL dialects (Postgres, Snowflake, Oracle...
etc.) have sprung up as different companies have implemented SQL, or expanded
it, for their own needs.

For this reason, SQLFluff allows creating *dialects*, which can have different
grammars from each other.

SQLFluff has all the dialects in the [`src/sqlfluff/dialects`](https://github.com/sqlfluff/sqlfluff/tree/main/src/sqlfluff/dialects) folder. The main
dialect file (that every other dialect ultimately inherits from) is the
[dialect_ansi.py](https://github.com/sqlfluff/sqlfluff/blob/main/src/sqlfluff/dialects/dialect_ansi.py) file.

In SQLFluff, a dialect is basically a file which inherits everything from the
original ANSI dialect, and then adds or overrides parsing segments. If a dialect
has the exact same `SELECT`, `FROM` and `WHERE` clauses as
ANSI but a different :`ORDER BY` syntax, then only the :`ORDER BY`
clause needs to overridden so the dialect file will be very small. For some of
the other dialects where there's lots of differences ([Microsoft T-SQL](../reference/dialects/tsql)!)
you may be overriding a lot more.

### Choosing a parent dialect

Inheritance is a way to reuse SQLFluff's grammar, not a claim that two database
engines support the same SQL. For example, Redshift inherits from PostgreSQL
because its grammar is a useful starting point; a PostgreSQL feature should
not automatically be accepted in Redshift. The [dialect reference](../reference/dialects/)
shows the current parent of each dialect.

When adding or changing syntax, consider:

- Is the syntax valid for every dialect that inherits from this one? If so,
  add it to their common parent. Otherwise, add or override it in the specific
  dialect.
- If creating a dialect, which existing grammar is the closest starting point?
  Choose for the syntax SQLFluff needs to parse, rather than the database's
  product lineage.
- Which downstream dialects inherit the segment or grammar you are changing?
  Check their fixtures and tests too, especially when changing a shared parent.

## Lexing

I kind of skipped this part, but before a piece of SQL can be *parsed*, it is
*lexed* - that is split up into symbols, and logical groupings.

An inline comment, for example, is defined as this:

```python
RegexLexer(
    "inline_comment",
    r"(--|#)[^\n]*",
    CommentSegment,
    segment_kwargs={"trim_start": ("--", "#")},
),
```

That is, anything after `--` or `#` to the newline. This allows us
to deal with that whole comment as one lexed block and so we don't need to
define how to parse it (we even give that a parsing segment name here -
`CommentSegment`).

For simple grammar addition, you won't need to touch the lexing definitions
as they usually cover most common ones already. But for slightly more
complicated ones, you may have to add to this. So if you see lexing errors
then you may have to add something here.

Lexing happens in order. So it starts reading the SQL from the start, until
it has the longest lexing match, then it chomps that up, files it away as a
symbol to deal with later in the parsing, and starts again with the remaining
text. So if you have `SELECT * FROM table WHERE col1 = 12345` it will not
break that up into `S`, `E`, `L`...etc., but instead into
`SELECT`, `*`, `FROM`, `table`...etc.

An example of where we had to override lexing, is in BigQuery we have
parameterised variables which are of the form `@variable_name`. The ANSI
lexer doesn't recognise the `@` sign, so you could add a grammar or
segment for that. But a better solution, since you don't need to know two parts
(`@` and `variable_name`) is to just tell the lexer to go ahead
and parse the whole thing into one big symbol, that we will then use later
in the parser:

```python
bigquery_dialect.insert_lexer_matchers(
    [
        RegexLexer("atsign_literal", r"@[a-zA-Z_][\w]*", CodeSegment),
    ],
    before="equals",
)
```

Note the `before="equals"` which means we tell the lexer the order of
preference to try to match this symbol. For example if we'd defined an
`at_sign` lexing rule for other, standalone `@` usage, then we'd
want this to be considered first, and only fall back to that if we couldn't
match this.

## Keywords

Most dialects have a keywords file, `dialect_<name>_keywords.py`, listing
the keywords. Some dialects just inherit their parent's keywords and then add
or recategorize some. Not quite as accurate as managing the actual keywords,
but a lot quicker and easier to manage usually!

Each keyword has a status:

- **Reserved**: a keyword everywhere. It can't be used as a bare name, such
  as a column called `select`.
- **Unreserved**: a keyword in some places, and an ordinary name in others.
- **Unimplemented**: the dialect's database doesn't have it, so it is just a
  name. The parts of inherited grammar that need it don't match in this
  dialect; the rest of each rule still does.
- **Future reserved**: the vendor says it will become reserved. This is a
  future status, not a present one: it never goes with reserved, but it can go
  with unreserved or unimplemented, or stand alone. Alone it says nothing about
  what parses today: the word has no present status.

Reserved, unreserved and unimplemented don't overlap.

If grammar uses a word (e.g. `"SELECT"`), the word needs a status in the
dialect, or you'll see an error like this (showing `"NAN"` has not been added
as a keyword in this dialect):

```bash
RuntimeError: Grammar refers to the 'NAN' keyword which was not found in the redshift dialect.
```

The parser raises this as soon as a statement reaches the rule that uses the
word, even if the statement doesn't contain it. So one missing keyword can stop
whole statements from parsing.

### Setting keywords

A dialect inherits every keyword's status from its parent and sets its own with
one call in its dialect file:

```python
mariadb_dialect.declare_keyword_sets(
    reserved=mariadb_dialect.keywords_set_from_multiline_string(
        mariadb_reserved_keywords
    ),
    reserved_mode="replace",
    unreserved=mariadb_dialect.keywords_set_from_multiline_string(
        mariadb_unreserved_keywords
    ),
    unimplemented=[],
    future_reserved=[],
    future_reserved_mode="replace",
    unspecified_parent_keywords="unreserved",
)
```

Each listed word gets that status. With `reserved_mode="replace"` the reserved
list is the complete list, and any reserved word the dialect inherits but
doesn't list becomes unreserved, or unimplemented with
`unspecified_parent_keywords="unimplemented"`; with `"add"` the parent's
reserved words stay. `unspecified_parent_keywords` says what happens to the
inherited keywords the call doesn't list: `"unreserved"` keeps them as
keywords, and `"unimplemented"` makes them unimplemented (this needs
`reserved_mode="replace"`). A dialect that follows its parent closely usually
wants `"unreserved"`; `"unimplemented"` suits one that only borrows its
parent's syntax and has lists complete for the server (see
`declare_keyword_sets()`'s docstring). To see what your lists leave out, run
`python utils/keyword_audit.py <dialect> --level info`: it lists each inherited
keyword your grammar needs that your lists don't cover, with where grammar uses
it. Step 3 of the guide in `utils/keyword_audit.py` says what to do with each.
Nothing is ever dropped from having a present status. Avoid clearing
`sets("reserved_keywords")` or `sets("unreserved_keywords")`: it drops the
parent's words, and any of the parent's grammar that uses one then fails the
audit, because it would crash the parser in your dialect.

The full guide, from the essentials to reconciling every keyword with your
database, is in the docstring at the top of `utils/keyword_audit.py`.

### The keyword audit

`utils/keyword_audit.py` audits every dialect, and
`test/dialects/keyword_reference_test.py` runs its checks in CI. It fails if:

- a word has two statuses that can't go together;
- grammar refers to a keyword or segment the dialect doesn't have (a word that
  is only future reserved counts: it has no present status);
- a keyword list holds something that isn't a word;
- the dialect's own grammar uses one of its unimplemented words;
- grammar uses a keyword the lexer can never make into one token;
- a parser registered as `<Word>KeywordSegment` doesn't match WORD;
- a reserved or unreserved word's `<Word>KeywordSegment` isn't a parser (for
  example a hand-made `Nothing()`);
- an unimplemented word has a hand-made matcher under its name, or a parser
  that makes a `KeywordSegment` accepts it;
- a keyword's `<Word>KeywordSegment` name is taken by a segment class, which
  is an error, since grammar using that keyword crashes the parser.

Each failure says what is wrong, where, and what has to become true, and is
written for someone who changed a parent dialect and doesn't know this one. If
you change a parent such as ANSI or MySQL, its children's tests tell you what
your change does to them.

### Finding these problems in any dialect

Run the test file directly, with dialect names as arguments:

```bash
python utils/keyword_audit.py tsql
```

It shows what the checks find in each named dialect and in every dialect that
inherits from it, and ends in PASS or FAIL. `--level notice` adds inherited
grammar each dialect's unimplemented words switch off; `--level info` adds the
keywords no grammar uses, inherited keywords grammar uses that the dialect
didn't declare, and words that are only future reserved. `--no-children` leaves out the sections for the dialects
that inherit from the named ones; they are still audited, and still count
toward PASS or FAIL. Passing means nothing crashes and no check fails, not
that a dialect's keyword lists match its database.

## Where to find the grammar for your database
-------------------------------------------

Now that you know about some of the tools SQLFluff provides for lexing and
parsing a SQL statement, what changes will you make to it?  While devising
ad-hoc changes to the grammar to fix particular issues can be better than
nothing, the best and most robust contributions will be created by consulting
the source of truth for the grammar of your dialect when mapping it to
SQLFluff segments and grammars. This will help you exhaustively find all
possible statements that would be accepted by the dialect.

Many computer languages are written using venerable tools like [Flex](https://en.wikipedia.org/wiki/Flex_(lexical_analyser_generator)) and
[Bison](https://en.wikipedia.org/wiki/GNU_Bison), or similar parser generators, and SQL database engines are no
exception. You can refer to the parser specification in the source code of
your database engine for the ultimate source of truth of how a SQL statement
will be parsed: you might be surprised at what your SQL engine will parse
due to gaps in the documentation!

You should also refer to the reference documentation for your SQL dialect
to get a concise high-level overview of what the statement grammar looks
like, as well as read of any further restrictions and intended use of the
grammar that you find. If your SQL engine is closed-source, then you'll
likely have only the reference documentation to work with. However, this
will always be a less-accurate resource than the bison grammar that's
actually used for code generation inside the database engine itself.

It is also extremely helpful to try parsing the queries that you put into
the test fixtures to make sure that they are actually parsable by the
database engine. They don't have to be *valid* queries per se (can refer
to non-existing table names, etc), but you should confirm that they are
*parsable*. We do not want to *require* that SQLFluff be able to parse a
statement that the actual database engine would reject: overeager matching
logic can create parsing issues elsewhere.

Here is a list of grammars and parsing techniques for some of the dialects
implemented by SQLFluff:

### ANSI SQL

Unfortunately, the ANSI SQL standard is not free. If you want a licensed
copy of the latest standard, it must be purchased: [Part 2](https://webstore.ansi.org/standards/iso/isoiec90752016-1646101) is the most
useful section for SQLFluff since it contains the grammar. There are,
however, other resources you can find on the Internet related to this
standard:

* [modern-sql.com/standard](https://modern-sql.com/standard): has a discussion
  on the various parts of the standard, and links to some older/draft versions
  of it that are out there.

* [jakewheat.github.io/sql-overview](https://jakewheat.github.io/sql-overview/):
  has a nice browsable view of (only) the BNF grammar.

* [web.cecs.pdx.edu/~len/sql1999.pdf](http://web.cecs.pdx.edu/~len/sql1999.pdf):
  a copy of the (much older) SQL:1999 standard.

* [developer.mimer.com/services/mimer-sql-validator/](https://developer.mimer.com/services/mimer-sql-validator/):
  the SQL-2016 validator can be used to verify if a query can be parsed using the ANSI
  standard.

### PostgreSQL

Simply Googling for `pg <statement>` will often bring up the documentation
for an older PG version. Please be sure you're referring to the latest version
of the documentation, as well as refer to the bison grammar.

* [PostgreSQL Bison grammar](https://github.com/postgres/postgres/blob/master/src/backend/parser/gram.y)
* [PostgreSQL Flex scanner](https://github.com/postgres/postgres/blob/master/src/backend/parser/scan.l)
* [More information about the parsing stage](https://www.postgresql.org/docs/current/parser-stage.html)
* [Reference documentation for Postgres SQL statements](https://www.postgresql.org/docs/current/sql-commands.html)

* To check if a statement is parseable, simply paste it into `psql`.
  If you get a `ERROR:  syntax error` then it means that it can't be
  parsed. These queries do not need to be parsed by SQLFluff; please do not
  include them in the main test fixtures. If you get a different error, then
  it means the query was parsed successfully, and might have failed for a
  different reason (e.g. non-existing column name, etc). In that case,
  it's probably best if SQLFluff can also parse it.

* The [pgsql-parser](https://www.npmjs.com/package/pgsql-parser) tool wraps
  the official PostgreSQL source code & bison grammar linked above into a
  simple CLI tool. You can use it if you want to view the exact parse
  tree that PG can see.

### MySQL

* [Reference documentation for MySQL SQL statements](https://dev.mysql.com/doc/refman/8.0/en/sql-statements.html)
* [MySQL Bison grammar](https://github.com/mysql/mysql-server/blob/8.0/sql/sql_yacc.yy)

* To check if a statement is parsable, simply paste it into `mysql`.
  Look for `ERROR 1064 (42000): You have an error in your SQL syntax`
  to indicate a parse error.

## Example of contributing a syntax fix

So that's a bit of theory but let's go through some actual examples of how
to add to the SQLFluff code to address any issues you are seeing. In this
I'm not going to explain about how to set up your Python development
environment (see the [Installation Guide](../guide/install) and the [`CONTRIBUTING.md`](https://github.com/sqlfluff/sqlfluff/blob/main/CONTRIBUTING.md) file
for that), nor how to manage Git (see our Using Git guide if new to
that, and we use the standard “Fork, and then open a PR” workflow common to
GitHub projects).

So assuming you know (or are willing to follow above guides to find out!)
how to set up Python environment, and commit via Git, how do you contribute
a simple fix to a dialect for syntax you want SQLFluff to support?

### Example 1

If we look at issue [#1520](https://github.com/sqlfluff/sqlfluff/issues/1520)
it was raised to say we couldn't parse this:

```sql
CREATE OR REPLACE FUNCTION public.postgres_setof_test()
RETURNS SETOF text
```

and instead returned this message

```bash
Found unparsable section: 'CREATE OR REPLACE FUNCTION crw_public.po...'
```

This was in the `postgres` dialect, so I had a look at
[dialect_postgres.py](https://github.com/sqlfluff/sqlfluff/blob/main/src/sqlfluff/dialects/dialect_postgres.py) and found the code in `CreateFunctionStatementSegment` which had the following:

```python
match_grammar = Sequence(
    "CREATE",
    Sequence("OR", "REPLACE", optional=True),
    Ref("TemporaryGrammar", optional=True),
    "FUNCTION",
    Sequence("IF", "NOT", "EXISTS", optional=True),
    Ref("FunctionNameSegment"),
    Ref("FunctionParameterListGrammar"),
    Sequence(  # Optional function return type
        "RETURNS",
        OneOf(
            Sequence(
                "TABLE",
                Bracketed(
                    Delimited(
                        OneOf(
                            Ref("DatatypeSegment"),
                            Sequence(
                                Ref("ParameterNameSegment"), Ref("DatatypeSegment")
                            ),
                        ),
                        delimiter=Ref("CommaSegment"),
                    )
                ),
                optional=True,
            ),
            Ref("DatatypeSegment"),
        ),
        optional=True,
    ),
    Ref("FunctionDefinitionGrammar"),
)
```

So it allowed returning a table, or a datatype.

Fixing the issue was as simple as adding the `SETOF` structure as
another return option:

```python
match_grammar = Sequence(
    "CREATE",
    Sequence("OR", "REPLACE", optional=True),
    Ref("TemporaryGrammar", optional=True),
    "FUNCTION",
    Sequence("IF", "NOT", "EXISTS", optional=True),
    Ref("FunctionNameSegment"),
    Ref("FunctionParameterListGrammar"),
    Sequence(  # Optional function return type
        "RETURNS",
        OneOf(
            Sequence(
                "TABLE",
                Bracketed(
                    Delimited(
                        OneOf(
                            Ref("DatatypeSegment"),
                            Sequence(
                                Ref("ParameterNameSegment"), Ref("DatatypeSegment")
                            ),
                        ),
                        delimiter=Ref("CommaSegment"),
                    )
                ),
                optional=True,
            ),
            Sequence(
                "SETOF",
                Ref("DatatypeSegment"),
            ),
            Ref("DatatypeSegment"),
        ),
        optional=True,
    ),
    Ref("FunctionDefinitionGrammar"),
)
```

With that code the above item could parse.

I added a test case (covered below) and submitted
[pull request #1522](https://github.com/sqlfluff/sqlfluff/pull/1522)
to fix this.

### Example 2

If we look at issue [#1537](https://github.com/sqlfluff/sqlfluff/issues/1537)
it was raised to say we couldn't parse this:

```sql
select 1 from group
```

And threw this error::

```bash
==== parsing violations ====
L:   1 | P:  10 |  PRS | Line 1, Position 10: Found unparsable section: 'from'
L:   1 | P:  14 |  PRS | Line 1, Position 14: Found unparsable section: ' group'
```

The reporter had also helpfully included the parse tree (produced by
`sqlfluff parse`)::

```bash
[L:  1, P:  1]      |file:
[L:  1, P:  1]      |    statement:
[L:  1, P:  1]      |        select_statement:
[L:  1, P:  1]      |            select_clause:
[L:  1, P:  1]      |                keyword:                                      'select'
[L:  1, P:  7]      |                [META] indent:
[L:  1, P:  7]      |                whitespace:                                   ' '
[L:  1, P:  8]      |                select_clause_element:
[L:  1, P:  8]      |                    literal:                                  '1'
[L:  1, P:  9]      |            whitespace:                                       ' '
[L:  1, P: 10]      |            [META] dedent:
[L:  1, P: 10]      |            from_clause:
[L:  1, P: 10]      |                unparsable:                                   !! Expected: 'FromClauseSegment'
[L:  1, P: 10]      |                    keyword:                                  'from'
[L:  1, P: 14]      |            unparsable:                                       !! Expected: 'Nothing...'
[L:  1, P: 14]      |                whitespace:                                   ' '
[L:  1, P: 15]      |                raw:                                          'group'
[L:  1, P: 20]      |    newline:                                                  '\n'
```

So the problem was it couldn't parse the `FromClauseSegment`. Looking at
that definition showed this:

```python
FromClauseTerminatorGrammar=OneOf(
    "WHERE",
    "LIMIT",
    "GROUP",
    "ORDER",
    "HAVING",
    "QUALIFY",
    "WINDOW",
    Ref("SetOperatorSegment"),
    Ref("WithNoSchemaBindingClauseSegment"),
),
```

So the parser was terminating as soon as it saw the `GROUP` and saying
*"hey we must have reached the end of the `FROM` clause"*.

This was a little restrictive so changing that to this solved the problem:

```python
FromClauseTerminatorGrammar=OneOf(
    "WHERE",
    "LIMIT",
    Sequence("GROUP", "BY"),
    Sequence("ORDER", "BY"),
    "HAVING",
    "QUALIFY",
    "WINDOW",
    Ref("SetOperatorSegment"),
    Ref("WithNoSchemaBindingClauseSegment"),
),
```

You can see we simply replaced the `"GROUP"` by a
`Sequence("GROUP", "BY")` so it would *only* match if both words were
given. Rechecking the example with this changed code, showed it now parsed.
We did the same for `"ORDER"`, and also changed a few other places in
the code with similar clauses and added a test case (covered below) and
submitted [pull request #1546](https://github.com/sqlfluff/sqlfluff/pull/1546)
to fix this.

### Example 3

As an example of using the reference grammar to fix an existing SQLFluff
grammar, [pull request #4744](https://github.com/sqlfluff/sqlfluff/pull/4744)
contributed the `CREATE CAST` / `DROP CAST` statements to SQLFluff
from scratch for both ANSI and PostgreSQL dialects. The first step when
contributing a new statement is to check whether the statement is part of the
ANSI standard. If it is, then you very likely should first start by adding a
generally vendor-neutral version to the SQLFluff ANSI dialect so that other
dialects can inherit from it. Every database engine deviates from the ANSI
standard in practice, but by adding a reasonably standard segment to the ANSI
dialect, you'll probably do a reasonable thing for most other database
dialects.

In this case, [CREATE and DROP CAST were indeed defined in the ANSI standard](https://jakewheat.github.io/sql-overview/sql-2016-foundation-grammar.html#_11_63_user_defined_cast_definition),
as quickly revealed by a quick search of the document::

```text
<user-defined cast definition> ::=
    CREATE CAST <left paren>  <source data type>  AS <target data type>  <right paren>
        WITH <cast function>
        [ AS ASSIGNMENT ]
```

So the first step was to read this ANSI BNF grammar and use it to build a
corresponding vendor-neutral `CreateCastSegment` in [dialect_ansi.py](https://github.com/sqlfluff/sqlfluff/blob/main/src/sqlfluff/dialects/dialect_ansi.py).

```python
class CreateCastStatementSegment(BaseSegment):
    """A `CREATE CAST` statement.
    https://jakewheat.github.io/sql-overview/sql-2016-foundation-grammar.html#_11_63_user_defined_cast_definition
    """
    type = "create_cast_statement"
    match_grammar: Matchable = Sequence(
        "CREATE",
        "CAST",
        Bracketed(
            Ref("DatatypeSegment"),
            "AS",
            Ref("DatatypeSegment"),
        ),
        "WITH",
        Ref.keyword("SPECIFIC", optional=True),
        OneOf(
            "ROUTINE",
            "FUNCTION",
            "PROCEDURE",
            Sequence(
                OneOf("INSTANCE", "STATIC", "CONSTRUCTOR", optional=True),
                "METHOD",
            ),
        ),
        Ref("FunctionNameSegment"),
        Ref("FunctionParameterListGrammar", optional=True),
        Sequence("FOR", Ref("ObjectReferenceSegment"), optional=True),
        Sequence("AS", "ASSIGNMENT", optional=True),
    )
   # Not shown: register the CreateCastStatementSegment in StatementSegment
```


As you work your way through the grammar, think about whether other parts
of the SQL language might contain similar elements. For example, here we
noticed that there are already segments we can reuse for data types, function
names, and function parameter lists. This helped simplify our new grammar,
as well as make it easy to centrally change those particular areas of the
grammar in other dialects. Also consider whether there are entire new segments
and grammars you should separately define in addition to the root statement
segment you're writing. Introducing new and reusing existing segments adds
structure to the SQLFluff parse tree that can make it easier for lint rules
to analyze the tree. *A strong indicator that there should be a shared*
*segment or grammar is when the reference grammar has a symbol that is reused*
*from multiple other symbols/statements*.

After writing the ANSI segment (and corresponding tests), it was time to move
on to the PostgreSQL grammar. In this case, a quick glance at the
[documentation](https://www.postgresql.org/docs/15/sql-createcast.html) shows
us that there are some notable differences from ANSI SQL:

* You can only specify `FUNCTION`. Other keywords like `ROUTINE`
  and `PROCEDURE` are rejected.

* The `SPECIFIC` keyword is not supported.

* Most importantly: PG provides some non-standard extensions which we'd like
  to include, like `WITHOUT FUNCTION` and `AS IMPLICIT`.

However, we should also consult the [bison grammar for CREATE CAST](https://github.com/postgres/postgres/blob/e0693faf797f997f45bee8e572e8b4288cc7eaeb/src/backend/parser/gram.y#L8938). Bison
grammars tend to be very lengthy and daunting, but the right techniques can
help you quickly and easily find what you're looking for:


* Search for a symbol by adding a `:` to the end of it.

* Start with the highest level of the thing you are looking for. For example,
  start with the top-level statement symbol. With PostgreSQL, all statements
  end with `Stmt`. Putting it all together, if we search for
  `CreateCastStmt:`, that takes us right to the definition for it.

* Drill down into deeper parts of the parser to learn more. For example, we
  see `function_with_argtypes` in the sequence; if we want to know what
  that means, search for `function_with_argtypes:` to find it.

Examining the Bison grammar can take a few extra minutes, but it can be
rewarding. You'll be surprised what you might learn. I've found entire
alternate spellings of keywords in there that were not in the documentation,
and which testing showed were indeed valid SQL!  The grammar in PG
documentation is [human-maintained](https://github.com/postgres/postgres/blob/master/doc/src/sgml/ref/create_cast.sgml) and not auto-generated, so there can
be and are gaps between what is parsable and what is documented.

A good approach if you're still learning might be to draft a segment from the
high-level documentation, and then systematically go through it with the bison
grammar and verify it's correct (and that you're not forgetting anything).

One aspect of bison grammars to be aware of is that the tend to be very
recursive, because it doesn't have the high-level constructs such as
`AnyOf`, `Delimited`, `Bracketed`, and so on that SQLFluff
provides. On the other hand, SQLFluff doesn't scale well with recursion.
Sometimes it's unavoidable and reasonable in many cases (e.g. parenthesized
expression) to refer to another segment recursively. But many times the
recursion is extremely trivial, and should always be rewritten using an
existing high-level SQLFluff concept. For example, this bison grammar defines
a bracketed comma-delimited list which would be better represented using
`Bracketed` and `Delimited` in SQLFluff::

```text
func_args:	'(' func_args_list ')'              { $$ = $2; }
            | '(' ')'                           { $$ = NIL; }
        ;
func_args_list:
            func_arg                            { $$ = list_make1($1); }
            | func_args_list ',' func_arg       { $$ = lappend($1, $3); }
        ;
```

### Example 4

As an example of using the reference grammar to fix an existing SQLFluff
grammar, [issue #4336](https://github.com/sqlfluff/sqlfluff/issues/4336)
reported that array slices were not being parsed correctly in PostgreSQL.
A simple `SELECT` statement was given that I further simplified to
the following test case:

```sql
SELECT a[2:2+3];
```

Obviously, we know that a simple query like `SELECT a;` would parse,
so it's surely related to the array access. I started by looking up the
bison grammar for PostgreSQL's `SELECT` statement and drilling down
into it to find an array accessor symbol; searching for `SelectStmt:`
proved to be a [lucky guess to start with](https://github.com/postgres/postgres/blob/e0693faf797f997f45bee8e572e8b4288cc7eaeb/src/backend/parser/gram.y#L12497-L12504):

```text
SelectStmt: select_no_parens            %prec UMINUS
            | select_with_parens        %prec UMINUS
        ;
```

Drilling down into the grammar via `SelectStmt` -->
`select_no_parens` --> `simple_select` --> `target_list`
--> `target_el` show that we are dealing with an `a_expr`, which
is the main symbol widely used to represent an expression throughout the
grammar. SQLFluff implements that as `ExpressionSegment` (and more
specifically `Expression_A_Grammar`). Looking further:
`target_el` --> `a_expr` --> `c_expr` --> `columnref`.
Which brings us to a key rule::

```text
columnref:	<snip>
            | ColId indirection
                {
                    $$ = makeColumnRef($1, $2, @1, yyscanner);
                }
```

Digging into `indirection`, we finally find where the array accessor
is happening::

```text
indirection:
            indirection_el                      { $$ = list_make1($1); }
            | indirection indirection_el        { $$ = lappend($1, $2); }
        ;
indirection_el: <snip>
            | '[' a_expr ']'
                {
                    A_Indices *ai = makeNode(A_Indices);
                    ai->is_slice = false;
                    ai->lidx = NULL;
                    ai->uidx = $2;
                    $$ = (Node *) ai;
                }
            | '[' opt_slice_bound ':' opt_slice_bound ']'
                {
                    A_Indices *ai = makeNode(A_Indices);
                    ai->is_slice = true;
                    ai->lidx = $2;
                    ai->uidx = $4;
                    $$ = (Node *) ai;
                }
        ;
opt_slice_bound:
            a_expr                              { $$ = $1; }
            | /*EMPTY*/                         { $$ = NULL; }
        ;
```

From this we observe:

* There is a sequence of indirection elements.

* There can be a simple array index provided, which is an expression.

* Most importantly, and most immediate to our problem, is the observation that
  each slice bound is optional, and if it is present, then it is an expression.

Now that we looked up the relevant PG grammar, we can dig into the
corresponding SQLFluff grammar in a similar top-down way:
`postgres.SelectStatementSegment` --> we see it's mostly a copy of
the ANSI select statement, so --> `ansi.SelectStatementSegment` -->
remember `Ref` always picks the dialect-specific grammar first -->
`postgres.SelectClauseSegment.match_grammar` -->
`ansi.SelectClauseElementSegment` -->
`ansi.BaseExpressionElementGrammar` -->
`ansi.ExpressionSegment` --> `ansi.Expression_A_Grammar` -->
`ansi.Expression_C_Grammar` --> `ansi.Expression_D_Grammar` -->
notice this at the end of the sequence --> `postgres.AccessorGrammar`
--> `postgres.ArrayAccessorSegment`. As you navigate, always remember to
check for dialect-specific grammar before falling back to the inherited grammar
(e.g. ANSI). Finally, we have found the part of the grammar that corresponds to
the `indirection_el` in the bison grammar!

```python
class ArrayAccessorSegment(ansi.ArrayAccessorSegment):
    """Overwrites Array Accessor in ANSI to allow n many consecutive brackets.
    Postgres can also have array access like python [:2] or [2:] so
    numbers on either side of the slice segment are optional.
    """
    match_grammar = Sequence(
        AnyNumberOf(
            Bracketed(
                Sequence(
                    OneOf(
                        OneOf(
                            Ref("QualifiedNumericLiteralSegment"),
                            Ref("NumericLiteralSegment"),
                        ),
                        Sequence(
                            OneOf(
                                Ref("QualifiedNumericLiteralSegment"),
                                Ref("NumericLiteralSegment"),
                                optional=True,
                            ),
                            Ref("SliceSegment"),
                            OneOf(
                                Ref("QualifiedNumericLiteralSegment"),
                                Ref("NumericLiteralSegment"),
                            ),
                        ),
                        Sequence(
                            OneOf(
                                Ref("QualifiedNumericLiteralSegment"),
                                Ref("NumericLiteralSegment"),
                            ),
                            Ref("SliceSegment"),
                            OneOf(
                                Ref("QualifiedNumericLiteralSegment"),
                                Ref("NumericLiteralSegment"),
                                optional=True,
                            ),
                        ),
                    ),
                ),
                bracket_type="square",
            )
        )
    )
```

Observing this, we can make a few observations. The most glaring are that:

* Only numeric literals are accepted! No expressions. Clearly, that's the
  source of the issue that the person reported.

* But while we are here, notice another problem we can fix: when a
  `SliceSegment` (a |colon|) is present, you're forced to include a
  numeric literal either before or after the SliceSegment. You can't have
  `[:]`, even though that's valid SQL that PG can parse.

At this point, it's a simple matter of simplifying & rewriting the grammar
to fix these shortcomings and better align it with the bison grammar, which
was done in [pull request #4748](https://github.com/sqlfluff/sqlfluff/pull/4748).

## Testing your changes

So you've made your fix, you've tested it fixed the original problem so just
submit that change, and all is good now?

Well, no. You want to do two further things:

* Test your change hasn't broken anything else. To do that you run the test
  suite.

* Add a test case, so others can check this in future.

To test your changes you'll need to have your environment set up (again see
the [CONTRIBUTING.md](https://github.com/sqlfluff/sqlfluff/blob/main/CONTRIBUTING.md) file for how to do that).

### Adding test cases for your changes

Adding a test case is simple. Just add a SQL file to [`test/fixtures/dialects/`](https://github.com/sqlfluff/sqlfluff/tree/main/test/fixtures/dialects)
in the appropriate dialect directory. You can either expand an existing SQL
file test case (e.g. if adding something similar to what's in there) or create
a new one.

I advise adding the original SQL raised in the issue, and if you have examples
from the official syntax, then they are always good test cases to add as well.
For example, the [Snowflake documentation has an example section](https://docs.snowflake.com/en/sql-reference/sql/select.html#examples) at the
bottom of every syntax definition so just copy all them into your example file
too.

You should also use the reference grammar to exhaustively test various pedantic
combinations of syntax. It doesn't have to be runnable. It just needs to parse
correctly into the right structure, and be a statement that can get past the
parsing stage of the database engine. The documentation often includes more
simple examples that might not reflect all the real-world possibilities. While
referring to the reference documentation / bison grammar, try to come up with
a statement that uses as much of the grammar as it can!

Be sure that you verify that the SQL statements in your test are
*actually parsable by the database engine!*  An easy way to do that is often
to copy/paste the statement into the console and try running it, or use a
CLI parsing tool that *uses the same source code as the database engine*
(e.g. pgsql-parser). An error is ok (e.g. invalid column name), as long as
it's not a syntax error from parsing. Check the reference section at the
top of this document for dialect-specific resources.

### YML test fixture files

In addition to the SQL files, we have auto-generated YAML counterparts for
them. The YAML contains the parsed version of the SQL, and having these in
our source code, allows us to easily see if they change, so if someone
redefines a syntax, which changes how a SQL statement is parsed, then
the SQL won't change but the parse tree does, so by having that in our
source code, and so checking that in with any pull request, we can spot
that and make sure we're comfortable the change is expected. For most
cases (except adding new test cases obviously!) you would not expect
unrelated YML files to change so this is a good check.

To regenerate all the YAML files when you add or edit any test fixture
SQL files run the following command:

```bash
tox -e generate-fixture-yml
```

You can also do the following to only generate for a particular dialect,
or only for new and changed files, which is often quicker:

```bash
tox -e generate-fixture-yml -- --dialect postgres
tox -e generate-fixture-yml -- --new-only
```

It takes a few mins to run, and regenerates all the YAML files. You can
then do a `git status` to see any differences.

When making changes, make sure to check the post-parse structure from the
test output or from the associated YAML file: check that each query element
is typed correctly. Typical bugs can be that a standalone keyword (such
as `INTERVAL`) is parsed as a function name, or that an element that
should be `date_part` is parsed as an `identifier`. Typically
there is no need to write assertions by hand, but it's the developer's
responsibility to verify the structure from auto-generated YAML. One should
not assume that everything is working just because no parsing error is raised.

### Running the test suite

For the basic setup, see the local testing section of the [CONTRIBUTING.md](https://github.com/sqlfluff/sqlfluff/blob/main/CONTRIBUTING.md)
file first.

There's a few ways of running the test suite. You could just run the
`tox` command, but this will run all the test suites, for various
python versions, and with and without dbt, and take a long time. Best to
leave that to our CI infrastructure. You just want to run what you need
to have reasonable confidence before submitting.

### Testing a single fixture

The `dialects_test` is parametrized to automatically pick all files
under `test/fixtures/dialects/`.

For example if you're adding or modifying
`dialects/hive/select_interval.sql`, you can test that with:

```bash
tox -e py39 -- -s test/dialects/dialects_test.py -k hive-select_interval.sql
```

The `-s` flag for pytest enables printing of post-parse structure,
which allows you to quickly check that each query element is typed
correctly. Same can be seen in the generated fixture YAML file.

To run it a bit faster, you can invoke `pytest` directly (requires
that you have activated the project venv):

```bash
pytest -s test/dialects/dialects_test.py -k hive-select_interval.sql
```

### Running all dialect tests

The following command runs just the dialect tests, for **all** dialects:

```bash
tox -e py39 -- test/dialects/dialects_test.py
```

The following command runs just the dialect tests, for **a specific** dialect:

```bash
tox -e py39 -- test/dialects/dialects_test.py -k ansi
```

Or, if making a dialect change to fix a rule that is incorrectly flagging,
you can just run the tests for that one rule, for example to run the
[LT01](../reference/rules/layout#lt01) tests:

```bash
tox -e py39 -- -k LT01 test
```

### Final checks before committing

For formatting and linting it's usually enough to rely on the [pre-commit hook](https://github.com/sqlfluff/sqlfluff/blob/main/CONTRIBUTING.md#pre-commit-config).

Run all tests (but only on one Python version, and without dbt):

```bash
tox -e py311
```

I like to kick that off just before opening a PR but does take ~10 minutes
to run.

If you want also coverage & linting, run this instead (takes even more time):

```bash
tox -e generate-fixture-yml,cov-init,py311,cov-report,linting
```

Also it should be noted that the coverage tests require several versions to
run (windows, and dbt) so can report missing coverage when run locally.

The rest can be left for the CI to check.

Regardless of what testing you do, GitHub will run the full regression suite
when the PR is opened or updated. Note first time contributors will need a
maintainer to kick off the tests until their first PR is merged.

### Ruff linting and formatting

These tools are run automatically by the `pre-commit hook`_, but can also be
run manually for those not using that.

We use [ruff](https://docs.astral.sh/ruff/) to lint our python code (being a linter ourselves we should
have high quality code!). Our CI, or the `tox` commands above will run
this and flag any errors.

In most cases running [ruff format](https://docs.astral.sh/ruff/formatter/) on the
python file(s) will correct simple formatting issues. For lint errors, run
`ruff check` and apply suggested fixes, or use `ruff check --fix` where possible.

## Submitting your change

We use the standard GitHub workflow so simply fork the repo, clone it locally,
make the change, push it to your fork, then open a pull request back to the
original SQLFluff repo. There’s lots more info in our Using Git guide
if you're new to Git.

Once you open the PR CI tests will run, and after 5-10mins should complete.
If all green, then a maintainer will pick it up as soon as they can. Have a
good, easy to understand, small PR with all the tests passing, makes it easier
to review so more likely to be merged quickly.

## Questions

Feel free to open up any issues on GitHub, or join the SqlFluff Slack
for any quick questions to the community/maintainers.
