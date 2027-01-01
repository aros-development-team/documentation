# Copyright (C) 2026, The AROS Development Team. All rights reserved.
"""Generate the MUI class reference independently of library function AutoDocs."""
import re
from collections import defaultdict
from pathlib import Path

SOURCE_FILES = ("list.c", "listview.c", "panelgroup.c", "string.c", "window.c")
SECTIONS = {"NAME", "SUPERCLASS", "DESCRIPTION", "SYNOPSIS", "FUNCTION",
            "INPUTS", "TAGS", "RESULT", "NOTES", "EXAMPLE", "BUGS",
            "SEE ALSO", "INTERNALS", "HISTORY", "METHODS", "ATTRIBUTES"}
# Underscores only act as markup at the end of a word (``name_``), so those
# inside identifiers such as MUIA_List_Active are left alone.
RST_MARKUP = re.compile(r"[\\*`|]|_(?![^\W_])")
HEADER = re.compile(r"^/\*{6}\s*(?P<class_name>[A-Za-z][A-Za-z0-9_]*)\.(?P<family>mui|mcc)/"
                    r"(?P<symbol>MUI[ACM]_[A-Za-z0-9_]+)\s+\*+\s*$", re.M)


def _escape_rst(text):
    """Escape characters which ReST would interpret as inline markup."""
    return RST_MARKUP.sub(r"\\\g<0>", text)


def _candidate_source_files(source_dir):
    """Keep required historical sources and discover additional native MUI blocks."""
    root = Path(source_dir)
    if not root.is_dir():
        raise FileNotFoundError(root)
    required = tuple(SOURCE_FILES)
    for name in required:
        path = root / name
        if not path.is_file() or path.is_symlink():
            raise FileNotFoundError(path)
    additional = []
    for path in sorted(root.glob("*.c")):
        if path.is_symlink():
            raise ValueError(f"Symlinked MUI source requires explicit ownership: {path}")
        if path.name in required:
            continue
        if HEADER.search(path.read_text(encoding="latin-1")):
            additional.append(path.name)
    return required + tuple(additional)

def _mcc_source_files(source_root):
    """Select only source-inline Zune MCC AutoDocs, not external .doc mirrors."""
    root = Path(source_root)
    if not root.is_dir() or root.is_symlink():
        raise FileNotFoundError(root)
    aros_root = root.parents[2].resolve()
    if not root.resolve().is_relative_to(aros_root):
        raise ValueError(f"MCC root escapes AROS source: {root}")
    selected = []
    for path in sorted(root.rglob("*.c")):
        if path.is_symlink() or not path.resolve().is_relative_to(aros_root):
            raise ValueError(f"MCC C source escapes AROS source: {path}")
        text = path.read_text(encoding="latin-1")
        if ".mcc/" in text and any(m["family"] == "mcc" for m in HEADER.finditer(text)):
            selected.append(path)
    return tuple(selected)


def read_mui_docs(source_dir, mcc_root=None):
    """Extract MUI class AutoDocs from the selected C source files.

    Read five mandatory Latin-1 source files. Return ``(class, symbol,
    sections)`` tuples, rejecting unterminated comments, duplicate sections,
    incorrect declared symbols, and duplicate symbols with ``ValueError``.
    Missing source files raise ``FileNotFoundError``.
    """
    result = []
    mui_sources = tuple(Path(source_dir) / n for n in _candidate_source_files(source_dir))
    mcc_sources = _mcc_source_files(mcc_root) if mcc_root is not None else ()
    for path in mui_sources + mcc_sources:
        if not path.is_file():
            raise FileNotFoundError(path)
        source = path.read_text(encoding="latin-1")
        for match in HEADER.finditer(source):
            if match["family"] != ("mcc" if path in mcc_sources else "mui"):
                continue
            end = source.find("*/", match.end())
            if end < 0:
                raise ValueError(f"Unterminated MUI AutoDoc: {path}: {match['symbol']}")
            current, sections = None, {}
            for line in source[match.end():end].splitlines():
                line = re.sub(r"^\s*\*(?: ?)", "", line).rstrip()
                if re.fullmatch(r"\*+", line.strip()):
                    continue
                heading = line.strip()
                if heading in SECTIONS:
                    if heading in sections:
                        raise ValueError(f"Repeated MUI section {heading}: {match['symbol']}")
                    current = heading
                    sections[heading] = []
                elif current:
                    sections[current].append(line)
            sections = {k: "\n".join(v).strip("\n") for k, v in sections.items()}
            declared = sections.get("NAME", "").strip().splitlines()[0].split(" --", 1)[0].split(" (", 1)[0].strip()
            if declared != match["symbol"]:
                raise ValueError(f"MUI AutoDoc symbol mismatch: {path}: {match['symbol']} vs {declared}")
            class_name = match["class_name"]
            if match["family"] == "mcc":
                class_name += ".mcc"
            result.append((class_name, match["symbol"], sections))
    # The same API symbol may legitimately be documented by different classes.
    seen = set()
    for class_name, symbol, _ in result:
        key = (class_name.casefold(), symbol.casefold())
        if key in seen:
            raise ValueError(f"Duplicate class AutoDoc symbol: {class_name}/{symbol}")
        seen.add(key)
    return result

def write_mui_docs(source_dir, target_dir, mcc_root=None):
    """Generate per-class ReST pages and an index for MUI AutoDocs.

    Skip NAME, INTERNALS, and HISTORY sections in output, render SYNOPSIS
    as literal text, escape ReST markup in all other sections, and write
    UTF-8 files. Return the entry and class counts.
    """
    docs = read_mui_docs(source_dir, mcc_root)
    target = Path(target_dir)
    target.mkdir(parents=True, exist_ok=True)
    classes = defaultdict(list)
    for class_name, symbol, sections in docs:
        classes[class_name].append((symbol, sections))
    index = ["MUI Class Reference", "===================", "",
             ".. Generated from AROS source. Do not edit.", ""]
    for class_name in sorted(classes):
        title = class_name if class_name.endswith(".mcc") else f"{class_name}.mui"
        slug = class_name.lower().replace(".mcc", "-mcc")
        lines = [title, "=" * len(title), "",
                 ".. Generated from AROS source. Do not edit.", ""]
        for symbol, sections in sorted(classes[class_name]):
            lines.extend([symbol, "-" * len(symbol), ""])
            for heading, body in sections.items():
                if heading in ("NAME", "INTERNALS", "HISTORY") or not body.strip():
                    continue
                lines.extend([heading.title(), "~" * len(heading), ""])
                if heading == "SYNOPSIS":
                    lines.extend(["::", ""] + ["   " + x for x in body.splitlines()])
                else:
                    lines.extend(["| " + _escape_rst(x) for x in body.splitlines()])
                lines.append("")
        filename = slug + ".en.rst"
        (target / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
        index.append(f"* `{title} <{slug}>`_ ({len(classes[class_name])} entries)")
    (target / "index.en.rst").write_text("\n".join(index) + "\n", encoding="utf-8")
    return len(docs), len(classes)
