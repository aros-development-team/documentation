# AutoDoc source declarations

The generator loads every `*.ini` file in this directory, in filename order.
Each file declares one source group; no central list is edited.

```ini
[source]
kind = library
path = arch/arm-native/soc/broadcom/2708/sdio
files = sdio_init.c
output = sdio
```

`kind` is `library`, `hidd`, `shell`, or `source_root`. `path` is relative to the AROS source root.
`scan` selects `files`, `directory`, or `tree`. If omitted, `files` selects
`files` mode; otherwise `directory` is used (the original behavior).

- `files`: `files` lists exact `.c` basenames.
- `directory`: selects immediate `.c` files.

For library and HIDD declarations, `output` names the page.
- `tree`: selects `.c` files from the root through `depth` subdirectory
  levels (positive integer). Requires `group = directory` and
  `output_prefix`; each source directory gets a page named by the prefix
  plus its root-relative directory path, joined with hyphens. `files`,
  `output` and `expected_symbols` are not valid in tree mode.

For historical library sources with nonstandard comment terminators,
`format = legacy` opts in to the legacy parser. It is allowed only with
`kind = library` and an explicit `files` list. Legacy section aliases
(`DESCRIPTION`, `NOTE`, `PORTABILITY`, `DIAGNOSTICS`, `AUTHOR`) retain their
contents in the generated Function/Notes sections; ordinary sources remain
on the unchanged standard parser.

Library entries enter the function index; HIDD entries retain their
separate HIDD output format. Tree directories without recognized AutoDocs
are skipped, as in the original per-class generator scans.

Shell entries use `kind = shell`, `path` and optional `files`; no `output`
is accepted because each command AutoDoc names its own page. Shell entries
support `files` and `directory` scans only; `tree` and `expected_symbols`
are not supported for Shell entries. A selected Shell directory must contain
at least one recognized AutoDoc.

Missing explicitly selected C sources, unknown options, duplicate
selections, output collisions, and unsupported kinds fail the build.
Optional source-root availability retains the original scanner behavior. New independent source groups add a
new `.ini` file; changes to parser semantics belong in separate patches.
`expected_symbols` is an optional comma-separated *exact* AutoDoc entry
inventory. When present, generation fails on missing, renamed, duplicated or
unexpected parsed entries. It is checked before any output for that declaration
is written; it is not a complete inventory of unselected AROS source files.

## Legacy source scan roots

The `source_root` kind selects an existing generic scanner without creating
new pages. Each root has one independent INI declaration:

```ini
[source]
kind = source_root
role = library
path = workbench/libs
```

`role` is `library`, `hidd`, `shell`, or `apps`. The shared registry loader
validates path containment and rejects duplicate `(role, path)` selections.
Normally only `kind`, `role`, and `path` are valid. Application roots may
add both `files` (exact comma-separated C basenames) and `names` (exact,
case-sensitive comma-separated AutoDoc NAME tokens). Each selected name
must occur exactly once in the selected files. Other AutoDocs in those
files are not published as applications. Missing files, missing names and
duplicate application output names fail generation. `scan`, `output` and
`expected_symbols` are not supported for source roots.

Root declarations are applied in their INI filename order within each role.
The migration uses `00-source-root-ROLE-NN.ini` names to retain the original
legacy scanner order, including intentionally overlapping roots. Missing
optional roots retain the legacy scanner's warning/skip behavior. A root
selects existing `create_lib_docs_dir`, `create_hidd_docs_dir`, `ShellDocList`,
or `AppsDocList` handling rather than pretending those outputs share a parser.

Per-file library/HIDD/Shell declarations remain separate from root selectors.
The source-specific processing paths (for example stdc math variants,
Regina's external Contrib source root and MUI classes) are not migrated by
this scan-root change.

## Optional legacy module selections

For independently located library or HIDD sources previously published only
when AutoDocs were present, `allow_empty = true` skips an empty source
selection. `allow_missing = true` additionally skips a missing directory and
requires `allow_empty = true`. These keys are limited to `library` and `hidd`;
they are not supported for `source_root`, `shell`, or `tree` selections.
The values are literal lowercase `true` or `false`; `allow_missing` is valid
only for directory scans. `allow_empty` cannot accompany `expected_symbols`.
A declared file that is missing from an existing directory remains a build
error.

Ordinary registry declarations remain strict. These switches preserve the
original empty-source and optional-directory behaviors of ramdrive, Poseidon,
ATA-HIDD and the two nested base-HIDD groups; they do not weaken source
containment, duplicate-file detection, output collisions, or AutoDoc audits.
