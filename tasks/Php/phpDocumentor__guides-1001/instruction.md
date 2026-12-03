# Numbered sections, figures, tables, code blocks and equations

guides builds a document tree from `toctree` directives and renders cross references with
`:ref:`, but it cannot number anything. Add numbering in the style of Sphinx and docutils:
numbered toctrees, the `sectnum` directive, numbered figures, tables and code blocks
(`numfig`), numbered equations, and the `numref` and `eq` text roles.

Everything below is about the HTML output. Other output formats must keep working but their
rendering of numbers is not specified. Output that involves none of the new options, roles,
directives or settings must not change.

The full contract follows; the syntax, settings and HTML the tests rely on are summarised
under **Interface** at the end.

## Requirements

### 1. The walk

Several numbers depend on the reading order of the whole project. That order is the order of a
walk that starts at the root document of the project (its index document):

- The content of a document is walked in document order, including content nested inside
  directives, lists, the cells of tables (header rows before body rows, row by row, cell by
  cell) and other blocks.
- When the walk meets a `toctree` directive it walks each document listed by that toctree, in
  the order the toctree lists them once rendered (after glob patterns are expanded and
  `:reversed:` is applied), right there - before the content that follows the toctree.
- Toctrees with `:hidden:` take part. Entries that are external links are skipped. `menu`
  directives do not take part.
- Each document is walked at most once, at its first occurrence. When the walk meets a document
  it has already walked, it skips it.

A document the walk never reaches receives no section, figure, table or code block numbers.

The position of a document in the walk is decided by the toctrees alone.

### 2. Numbered toctrees

The `toctree` directive accepts a `:numbered:` option, either as a flag or with a positive
whole number `N`.

**Numbered scope.** A toctree with `:numbered:` that is not inside a numbered scope opens one.
A document walked from a toctree in a numbered scope is in that scope, and so is every toctree
in that document, with or without the option. `:numbered:` on a toctree that is already in a
numbered scope has no effect.

**Places and numbered children.** Think of every toctree entry as replaced, where the toctree
stands, by the top-level items of the entry document: its top-level sections, and the
replacements of its toctrees that are outside any section. Every section and every such item
then has a parent place:

- a section's parent place is the section it is nested in; a top-level section's parent place
  is the place its document was entered at;
- the items replacing the entries of a toctree have the toctree's place as parent place: the
  section the toctree stands in, or - when it stands outside any section - the place its
  document was entered at.

The root document is entered at a place without a number. The numbered children of a place are
those of its children that receive a number, counted in walk order. The k-th numbered child of
a place numbered `S` is numbered `S.k`; the k-th numbered child of a place without a number is
numbered `k`.

In a numbered scope every section receives a number, unless the depth limit forbids it. Outside
of every numbered scope (and outside `sectnum`, below) sections receive no number. The root
document is never in a numbered scope.

**Depth.** With `:numbered: N` a section receives a number only if that number has at most
`D + N` components, where `D` is the number of components of the number of the place the
toctree stands in (0 when that place has no number). The bare flag sets no limit. The value
`0`, and any value that is not a positive whole number, leaves the toctree unnumbered; a value
that is not a whole number also logs a warning.

### 3. The `sectnum` directive

`.. sectnum::` (alias `.. section-numbering::`) numbers the sections of the document it is
written in. Only the first one in a document counts, wherever it is written. Options:

- `:depth:` - a positive whole number: how many levels are numbered. Default: all.
- `:start:` - a whole number, the number of the first section. Default: 1.
- `:prefix:` and `:suffix:` - text written before and after each number where it is shown in
  a heading or menu entry (section 4). Default: empty. They are not part of the number itself.

The top-level sections of the document are its title and are not numbered. The sections below
them are numbered as numbered children of one shared place without a number, starting at
`start`: `start`, `start+1`, ..., and their subsections `start.1` and so on, up to `depth`
levels. That shared place also stands for the title sections themselves and for the place the
document was entered at: whatever has one of them as its parent place is a numbered child of
the shared place. Invalid `:depth:` or `:start:` values log a warning and are ignored.

`sectnum` takes effect only in a document the walk reaches, and only if that document is not
walked from a toctree in a numbered scope; in that case the directive is ignored (a warning is
logged) and the toctree numbers the document. Within a `sectnum` document, a toctree with
`:numbered:` opens a numbered scope at the place it stands in, as in section 2 (so its entries
are numbered below the `sectnum` number of that section); the entries of a toctree without
`:numbered:` are not numbered by the `sectnum` of the document that lists them.

The directive itself renders nothing.

### 4. Showing section numbers

- The heading element (`h1` ... `h6`) of a numbered section starts with
  `<span class="section-number">TEXT </span>` - `TEXT` followed by one space - before the
  title. For a section numbered by a toctree `TEXT` is the number followed by a full stop
  (`2.1.`); for a section numbered by `sectnum` it is prefix, number and suffix (`A-3)` for
  prefix `A-`, number `3` and suffix `)`).
- A menu entry that links to a numbered section shows the same span at the start of its link
  text. A menu entry that links to a document shows the span of the document's first top-level
  section. This applies to toctree listings, `contents` listings, `menu` listings, and the
  navigation menus and breadcrumbs of the bootstrap theme.

### 5. Numbered figures, tables and code blocks (`numfig`)

Enabled by the `numfig` setting - in `guides.xml`, the `numfig` attribute of the `guides`
element: `numfig="true"` enables it, `numfig="false"` (the default) disables it. When it is
disabled nothing in this section applies, and `numref` references to figures, tables and code
blocks do not resolve.

**Numbered items.**

- a figure whose content starts with a paragraph - the caption of the figure;
- a table made by the `table`, `list-table` or `csv-table` directive with a non-empty
  `:caption:` option - the caption of the table (the argument of these directives is not a
  caption);
- a code block (`code-block` or `literalinclude`) with a non-empty `:caption:` option.

Figures, tables and code blocks are counted separately.

**Numbers.** Items are taken in walk order; a table comes before the content of its own cells. Let `S` be the number of the nearest section of the
item's own document that encloses the item and has a number, and `d` the `numfig-secnum-depth`
setting (the `numfig-secnum-depth` attribute of the `guides` element: a whole number, default
1). If `d > 0` and `S` exists, the prefix `P` is made of the first `d` components of `S` (all of
them if `S` has fewer) and the item is numbered `P.k`, where `k` counts the items of its kind
with that same prefix, across the whole project. Otherwise it is numbered `k`, where `k` counts
the items of its kind without a prefix across the whole project.

**Formats.** The text that stands for a number is a format in which `%s` is replaced by the
number. Defaults: figure `Fig. %s`, table `Table %s`, code block `Listing %s`, section
`Section %s`. They are configured with an optional `numfig-format` element inside `guides`, with
the optional attributes `figure`, `table`, `code-block` and `section`:

```xml
<guides xmlns="https://www.phpdoc.org/guides" numfig="true" numfig-secnum-depth="2">
    <numfig-format figure="Figure %s" code-block="Example %s"/>
</guides>
```

**Display.** The caption of a numbered item starts with
`<span class="caption-number">LABEL </span>` (`LABEL` followed by one space), where `LABEL` is
the format of its kind applied to its number:

- figures: the first child of the `figcaption` element;
- tables: the first child of the `caption` element;
- code blocks: inside the `div` with class `code-block-caption`, right before the
  `span` with class `caption-text`.

### 6. The `numref` role

`` :numref:`label` `` or `` :numref:`text <label>` ``.

A label is a hyperlink target (`.. _label:`) written immediately before a section heading, a
figure, a table directive or a code block (several labels may be stacked). Labels are matched as
`:ref:` matches them.

A reference resolves when the labelled section has a number, or the labelled figure, table or
code block has a number. It is rendered as a link (`a` element) to the place `:ref:` would link
the same label to, with this text:

- without text of its own: the format of the target's kind applied to the target's number -
  for a section the number itself, without prefix, suffix or full stop (`Section 2.1`);
- with text of its own: that text, in which `%s` and `{number}` are replaced by the number and
  `{name}` by the name of the target - the title of a section, the caption of a figure, table or
  code block as plain text (the caption of a figure is the text of its first paragraph).

Any other reference - unknown label, a label on something else, a target without number - logs
a warning and is rendered as plain text, without a link: its own text exactly as written, or the
label when it has none.

### 7. Equations and the `eq` role

The `math` directive accepts a `:label:` option. A `math` directive with a non-empty label is a
numbered equation:

- with `numfig` disabled, the labelled equations of each document are numbered `1`, `2`, ... in
  document order, in every document whether the walk reaches it or not;
- with `numfig` enabled, they are numbered like figures (section 5), as a kind of their own,
  and only in documents the walk reaches.

A numbered equation is rendered as
`<div class="math-equation" id="ID"><span class="eqno">(N)</span>` followed by the `math`
element exactly as before, and `</div>`. `N` is its number. `ID` is the label normalised the way
guides normalises anchor names (a lowercase label made of letters, digits and hyphens is kept
as it is). Equations without a label render as before.

`` :eq:`label` `` refers to a numbered equation: a link to it (`#ID` in the document of the
equation) with the text `(N)`. When no equation has that label a warning is logged and the role
renders the label as plain text.

Equation labels are a namespace of their own: `:ref:` and `:numref:` do not see them, and
hyperlink targets are not equation labels.

## Interface

The tests render small projects with the existing `run` command and read the HTML it writes.
They use no new PHP class or method; everything they rely on is listed here and specified above.

### reStructuredText

- `toctree` option `:numbered:` - a flag, or a positive whole number of levels.
- Directive `sectnum`, alias `section-numbering`, with the options `:depth:`, `:start:`,
  `:prefix:` and `:suffix:`.
- `math` directive option `:label:`.
- Text role `numref`: `` :numref:`label` `` and `` :numref:`text <label>` ``; in the text,
  `%s`, `{number}` and `{name}` are placeholders.
- Text role `eq`: `` :eq:`label` ``.

### Configuration (`guides.xml`)

Attributes of the `guides` element:

- `numfig` - `true` or `false` (default `false`);
- `numfig-secnum-depth` - a whole number (default `1`).

Optional child element `numfig-format` of `guides`, with the optional attributes `figure`,
`table`, `code-block` and `section`, each a format in which `%s` stands for the number.

```xml
<guides xmlns="https://www.phpdoc.org/guides" numfig="true" numfig-secnum-depth="2">
    <numfig-format figure="Figure %s" table="Tab. %s" code-block="Example %s" section="Chapter %s"/>
</guides>
```

The bootstrap theme is selected as before: `theme="bootstrap"` and
`<extension class="phpDocumentor\Guides\Bootstrap"/>`.

### HTML

- `<span class="section-number">TEXT </span>` - first child of the heading of a numbered
  section, and at the start of the link text of a menu entry (toctree, `contents` and `menu`
  listings, bootstrap navigation and breadcrumbs) that links to a numbered section or document.
- `<span class="caption-number">LABEL </span>` - first child of a figure's `figcaption`, first
  child of a table's `caption`, and right before the `span.caption-text` inside a code block's
  `div.code-block-caption`.
- `<div class="math-equation" id="ID"><span class="eqno">(N)</span>` ... `</div>` around the
  `math` element of a numbered equation.
- `numref` and `eq` references that resolve are `a` elements; those that do not are plain text.

### Names used only by the tests

The tests write their own reStructuredText fixtures. Every label target they use is defined in
those fixtures with the `.. _label:` syntax described under `numref` above, so the implementation
never has to know these names: `_about`, `_bare`, `_cell`, `_code`, `_fig`, `_intro`, `_later`,
`_one`, `_other`, `_para`, `_second`, `_setup`, `_tab`, `_target`, `_two` (written as `.. _about:`,
`.. _bare:`, `.. _cell-fig:`, `.. _code-x:`, `.. _fig-x:`, `.. _intro:`, `.. _later:`,
`.. _one-doc:`, `.. _one-name:`, `.. _other-name:`, `.. _para:`, `.. _second:`, `.. _setup:`,
`.. _tab-x:`, `.. _target:`, `.. _two-doc:`). `__construct` appears only as the constructor of a
helper class inside the tests; the implementation does not provide or call it.
