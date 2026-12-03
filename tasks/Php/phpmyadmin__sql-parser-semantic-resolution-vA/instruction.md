# Problem statement

The library parses SQL into a syntax tree: it can tell you that a statement
selects three expressions and reads from two tables, and it records the text of
each part. What it cannot tell you is what those expressions actually *mean* —
which table and column each selected item comes from, what the result set's
column names are, or whether a name a statement uses can be resolved at all.

A caller who needs that today has to walk the tree and re-derive it by hand, and
must reimplement the rules that decide it: that an alias replaces the name of the
table it is attached to, that `*` stands for a particular ordered list of
columns, that a name may be resolved by one clause and rejected by another, that
a column joined with `USING` appears once rather than twice, that a derived table
publishes its own column names to the query around it, and that a common table
expression is visible to what follows it.

Add a resolution layer over the parsed tree. Given a statement and a description
of the tables available, it reports the result set the statement produces — each
output column's name and, where the column comes straight from a table, which
table and column it came from — together with the names the statement uses that
cannot be resolved, each with a reason.

Resolution never throws for a statement that parses: names that cannot be
resolved are reported, not raised, so a caller gets the whole picture in one
pass.

## Requirements

# Requirements

All behaviour is observable through the public API. Terms:

- "catalog" — the description of available tables and their ordered columns that
  the caller supplies.
- "scope" — the set of names a clause may resolve a reference against.
- "output column" — one column of the result set the statement produces.
- "origin" — the table and column an output column comes from, when it comes
  straight from a table rather than from a computed expression.

Resolution is performed on a statement that has already parsed. It never throws
because of the statement's content: anything that cannot be resolved is reported
as an error entry.

## 1. Output columns

1.1 A statement's output columns are reported in the order they are written.

1.2 A selected item that is a plain column reference has an origin: the table it
resolves to and the column within it. Its output name is the column's name as
written, without any qualifier.

1.3 A selected item that is not a plain column reference has no origin and is
marked computed. Its output name is the text of the expression as written.

1.4 An alias sets the output name, for plain column references and computed
expressions alike. An aliased plain column reference keeps its origin.

1.5 The origin's table is the table's own name, never the alias it was given.

1.6 A selected item whose name cannot be resolved still produces an output
column: its name is the alias when there is one and otherwise the name as
written, and it has no origin. The reason it could not be resolved is reported
as an error.

## 2. Expanding `*`

2.1 `*` stands for every column of every table in scope for the FROM clause,
tables in the order they are written and columns in the order the catalog gives
them.

2.2 `qualifier.*` stands for the columns of that one table. An unresolvable
qualifier is an error and contributes no output columns.

2.3 Columns brought in by `*` have origins, exactly as in 1.2.

2.4 `*` alongside other selected items expands in place, keeping the written
order of the selected items.

## 3. What the FROM clause puts in scope

3.1 A table written without an alias is in scope under its own name.

3.2 A table written with an alias is in scope under the alias **only**. Its own
name is then not in scope, and using it as a qualifier is an unresolvable
qualifier.

3.3 A derived table — a parenthesised statement in the FROM clause — is in scope
under its alias, and its columns are the output columns of the statement inside
it, resolved by these same rules. A derived table without an alias is an error.

3.4 A derived table's columns carry the origins of the statement inside it: a
column that came straight from a table keeps that table and column, and one that
was computed inside the derived table stays computed.

3.5 A name introduced by a WITH clause is in scope for the query that follows
it, as in section 7.

3.6 A table named in the FROM clause that the catalog does not describe is an
error, and contributes nothing to the scope.

## 4. Resolving a reference

4.1 An unqualified name is looked for among the columns of the tables in scope,
in the order those tables are written. Found in exactly one table, it resolves to
that table. Found in more than one, it is ambiguous, which is an error. Found in
none, section 4.3 applies.

4.2 A qualified name resolves against the one table its qualifier names. If the
qualifier names nothing in scope, that is an unresolvable qualifier; if the table
has no such column, that is an unresolvable column.

4.3 A name that no table in the current scope provides is looked for in the
enclosing scopes, from the nearest outwards, so a statement nested inside another
may refer to the outer statement's tables. Only when no enclosing scope provides
it is it an unresolvable column.

## 5. Columns joined by name

5.1 A join written with `USING (c, ...)` requires each named column to exist on
both sides; one that does not is an unresolvable column.

5.2 Such a column is a single column of the result: `*` expands it once, with the
origin of the **left** side, and it is not reported as ambiguous. In the result
of `*`, the columns joined by name come first, in the order the join names them,
then the remaining columns of the left side, then the remaining columns of the
right side.

5.3 A reference to such a column resolves to the left side.

5.4 `NATURAL JOIN` behaves as a join using every column name the two sides have
in common, taken in the order the left side gives them, and 5.2 and 5.3 apply to
those columns.

## 6. Which clauses can see output names

6.1 The output names a statement defines — the alias, or the column name where
there is no alias — are visible to GROUP BY, HAVING and ORDER BY, and are not
visible to WHERE or to a join's ON condition.

6.2 In GROUP BY, HAVING and ORDER BY an unqualified name is resolved against the
output names first; only if it is not one of them is it resolved as in section 4.

6.3 In WHERE and in ON, a name is resolved as in section 4 only. A name that is
an output name and not a column of any table in scope is an unresolvable column
there.

6.4 A qualified name is always resolved as in section 4, in every clause,
including GROUP BY, HAVING and ORDER BY.

## 7. WITH clauses

7.1 Each name a WITH clause introduces has the output columns of its own
statement, resolved by these rules.

7.2 When a WITH clause gives an explicit column list, those names are the
columns, in that order, and they must be as many as the statement inside
produces; a mismatch is an error and the explicit list stands.

7.3 A name introduced by a WITH clause is in scope for the statements introduced
after it and for the query that follows, and is not in scope for the statements
introduced before it.

7.4 In a recursive WITH clause, the name being introduced is also in scope inside
its own statement. Its columns there are the explicit column list when one is
given, and otherwise the output columns of the first branch of that statement.

7.5 A name introduced by a WITH clause takes precedence over a catalog table of
the same name for the statements it is in scope for.

## 8. Combined statements

8.1 A statement combined with another by `UNION`, `UNION ALL`, `INTERSECT` or
`EXCEPT` has the output columns of its **first** branch.

8.2 Every branch must produce the same number of output columns; a branch that
does not is an error, reported once for that branch.

8.3 Each branch is resolved in its own scope, and errors from every branch are
reported.

8.4 An ORDER BY that follows a combined statement resolves only against the
output names of the first branch. A qualified name there is an error.

## 9. What is reported

9.1 Resolution reports the output columns and the errors, and whether there were
any errors.

9.2 An error carries a code from the documented set, the name that could not be
resolved where there is one, and the clause it was found in.

9.3 Error codes: `unknown_table`, `unknown_column`, `ambiguous_column`,
`unknown_qualifier`, `missing_alias`, `branch_arity`, `column_list_arity`,
`qualifier_not_allowed`, `not_grouped` (section 13), `ordinal_out_of_range`
(section 14), `ambiguous_output` (section 15).

9.4 Clause names: `select`, `from`, `join_on`, `join_using`, `where`,
`group_by`, `having`, `order_by`, `with`.

9.5 Errors are reported in a deterministic order: by clause, in the order the
clauses are listed in 9.4, then by the name, compared as a string, then by code,
compared as a string. Identical entries are reported once.

9.6 A statement with no resolvable table still reports what it can: the error for
the table, and the selected items it could not resolve.

## 10. Determinism and independence

10.1 Resolving the same statement twice against the same catalog reports the
same thing.

10.2 Resolution does not modify the statement, the catalog, or anything else the
caller owns.

10.3 Resolution of one statement is independent of any earlier resolution.

## 11. Whether a column can be null

Every output column also reports whether it can be null. The catalog says which
of a table's columns are nullable; the rest of the rules follow from the shape of
the query.

11.1 A column taken straight from a table is nullable exactly when the catalog
says that column is nullable.

11.2 An outer join preserves one side and may leave the other absent. In
`LEFT JOIN` the right side may be absent; in `RIGHT JOIN` the left side may be
absent. Every column reached through a side that may be absent is nullable,
whatever the catalog says about it.

11.3 `INNER JOIN`, `CROSS JOIN` and a plain `JOIN` leave nullability unchanged.

11.4 A column joined by name (section 5) is taken from the left side, and is
nullable when the side it is taken from may be absent or when the catalog
already made it nullable.

11.5 A computed output column is nullable, except that a `COUNT` of anything is
not.

11.6 A derived table, and a name introduced by a WITH clause, publish the
nullability of their own output columns, and that travels outwards: a column
that is nullable inside one of them is nullable outside it.

11.7 Nullability that an outer join introduces applies to the columns of the
relation as a whole, including the columns a derived table or a WITH name
published.

## 12. Reconciling the branches of a combined statement

12.1 The output names of a combined statement come from its first branch, as in
8.1.

12.2 An output column of a combined statement keeps an origin only when every
branch resolves the column at that position to the same table and the same
column. Otherwise it has no origin.

12.3 An output column of a combined statement is nullable when the column at
that position is nullable in any branch.

12.4 A branch that produces a different number of output columns takes no part
in 12.2 and 12.3, and is reported as in 8.2.

## 13. Grouping

13.1 When a statement has a GROUP BY clause, every output column that has an
origin must be grouped. An output column is grouped when the GROUP BY clause
names it: by its output name, by a qualified or unqualified reference that
resolves to the same table and column, or by its position as in section 14.

13.2 An output column that has no origin — a computed one — does not have to be
grouped.

13.3 An output column with an origin that is not grouped is an error, reported
against the name the output column carries, in the select clause.

13.4 Requirement 13.1 applies to the columns `*` expanded just as it does to
ones written out.

13.5 A statement without a GROUP BY clause is not subject to 13.1, however many
aggregates it selects.

## 14. Referring to an output column by position

14.1 In GROUP BY and ORDER BY, a whole number refers to an output column by
position, counting from one, after `*` has been expanded.

14.2 A position below one, or beyond the number of output columns, is an error.

14.3 A position used in GROUP BY groups the output column it refers to, for the
purposes of section 13.

14.4 After a combined statement, a position in ORDER BY refers to an output
column of the first branch.

## 15. Output names that repeat

15.1 A statement may produce two output columns with the same name; that is not
an error in itself.

15.2 A reference in GROUP BY, HAVING or ORDER BY to a name that more than one
output column carries is an error, and is not then resolved against the tables
in scope.

15.3 A qualified reference is unaffected by 15.2, since it is resolved against
the tables in scope as in 6.4.

## 16. Statements written inside other statements

16.1 A statement written in the select list or in a WHERE condition is resolved
with the enclosing statement's relations available to it, as in 4.3, and the
names it cannot resolve are reported against the clause it appears in.

16.2 A derived table in the FROM clause does **not** see the other relations of
that same FROM clause. A reference to one of them is unresolvable.

16.3 A derived table written as `LATERAL` does see the relations written before
it in the same FROM clause, and not those written after it.

16.4 A statement written inside another still follows every rule in this
document, including the ones about `*`, grouping and combined statements.

## 17. Error codes added by sections 11 to 16

17.1 Codes: `not_grouped`, `ordinal_out_of_range`, `ambiguous_output`, in
addition to those in 9.3.

17.2 They are reported in the order 9.5 defines, like every other error.

## Interface

# Interface

Everything new lives in one namespace:

```php
namespace PhpMyAdmin\SqlParser\Semantics;
```

## Catalog — what tables exist

```php
final class Catalog
{
    /**
     * @param array<string, list<string>> $tables   table name => ordered column names
     * @param array<string, list<string>> $nullable table name => the columns of it that may be null
     */
    public function __construct(array $tables = [], array $nullable = []);

    /**
     * @param list<string> $columns  ordered column names
     * @param list<string> $nullable the columns of this table that may be null
     */
    public function addTable(string $name, array $columns, array $nullable = []): self;

    public function hasTable(string $name): bool;

    /** @return list<string> ordered column names; empty when the table is unknown */
    public function columnsOf(string $name): array;
}
```

Table and column names are matched without regard to case; the names reported
back are the ones the catalog was given.

## OutputColumn — one column of the result set

```php
final class OutputColumn
{
    public function name(): string;

    /** The table the column comes from, or null when computed. */
    public function table(): ?string;

    /** The column it comes from, or null when computed. */
    public function column(): ?string;

    public function isComputed(): bool;

    /** Whether this column can be null, as section 11 defines it. */
    public function isNullable(): bool;
}
```

## ResolutionError — one name that could not be resolved

```php
final class ResolutionError
{
    public const UNKNOWN_TABLE = 'unknown_table';
    public const UNKNOWN_COLUMN = 'unknown_column';
    public const AMBIGUOUS_COLUMN = 'ambiguous_column';
    public const UNKNOWN_QUALIFIER = 'unknown_qualifier';
    public const MISSING_ALIAS = 'missing_alias';
    public const BRANCH_ARITY = 'branch_arity';
    public const COLUMN_LIST_ARITY = 'column_list_arity';
    public const QUALIFIER_NOT_ALLOWED = 'qualifier_not_allowed';
    public const NOT_GROUPED = 'not_grouped';
    public const ORDINAL_OUT_OF_RANGE = 'ordinal_out_of_range';
    public const AMBIGUOUS_OUTPUT = 'ambiguous_output';

    public const CLAUSE_SELECT = 'select';
    public const CLAUSE_FROM = 'from';
    public const CLAUSE_JOIN_ON = 'join_on';
    public const CLAUSE_JOIN_USING = 'join_using';
    public const CLAUSE_WHERE = 'where';
    public const CLAUSE_GROUP_BY = 'group_by';
    public const CLAUSE_HAVING = 'having';
    public const CLAUSE_ORDER_BY = 'order_by';
    public const CLAUSE_WITH = 'with';

    public function code(): string;

    /** The name that could not be resolved, or null when the error is not about one. */
    public function name(): ?string;

    public function clause(): string;
}
```

## Resolution — the result

```php
final class Resolution
{
    /** @return list<OutputColumn> in the order the statement writes them */
    public function outputColumns(): array;

    /** @return list<ResolutionError> in the order requirement 9.5 defines */
    public function errors(): array;

    public function hasErrors(): bool;

    /** @return list<string> the output column names, in order */
    public function outputNames(): array;
}
```

## Resolver — the entry point

```php
final class Resolver
{
    public function __construct(Catalog $catalog);

    /**
     * Resolve one parsed statement. Accepts the statement objects the parser
     * produces for a SELECT and for a statement with a WITH clause; any other
     * statement resolves to an empty result with no errors.
     */
    public function resolve(\PhpMyAdmin\SqlParser\Statement $statement): Resolution;
}
```

## Notes

- No constraint is placed on internal structure, helper classes, file layout or
  algorithm. Only the symbols above are required to exist.
- Nothing already public in the library changes signature, default or behaviour.
- `Resolver::resolve()` does not throw for a statement that parsed.
