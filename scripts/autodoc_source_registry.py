# Copyright (C) 2026, The AROS Development Team. All rights reserved.
"""Load independent AutoDoc source declarations for the existing generator."""

import configparser
import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Optional, Tuple


_OUTPUT = re.compile(r"[a-z][a-z0-9_.-]*\Z")
_ALLOWED_KEYS = frozenset(("kind", "path", "files", "output", "expected_symbols",
                           "scan", "depth", "group", "output_prefix", "format", "role",
                           "allow_empty", "allow_missing", "names"))
_KINDS = frozenset(("library", "hidd", "shell", "source_root"))
_SCANS = frozenset(("files", "directory", "tree"))


@dataclass(frozen=True)
class SourceDeclaration:
    """Describe one validated C source selection and its output name.

    Origin is the INI declaration; directory and filenames select
    source files. Kind selects the parser; output names the library or
    HIDD page, while Shell commands retain their own AutoDoc names.
    """
    origin: Path
    kind: str
    directory: Path
    filenames: Optional[Tuple[str, ...]]
    output: Optional[str]
    expected_symbols: Optional[Tuple[str, ...]] = None
    from_tree: bool = False
    parser_format: str = "standard"
    root_role: Optional[str] = None
    allow_empty: bool = False
    names: Optional[Tuple[str, ...]] = None


def _relative_path(value, origin, field, allow_separator=True):
    """Reject traversal, absolute paths and file-list directory components."""
    if not value or "\\" in value or "\x00" in value:
        raise ValueError(f"{origin}: invalid {field}: {value!r}")
    p = PurePosixPath(value)
    if p.is_absolute() or any(part in (".", "..") for part in value.split("/")):
        raise ValueError(f"{origin}: invalid {field}: {value!r}")
    if not allow_separator and "/" in value:
        raise ValueError(f"{origin}: {field} must be a filename: {value!r}")
    return p


def _within_source(root, relative, origin):
    """Resolve a declared path without permitting source-tree escape."""
    path = root.joinpath(*relative.parts)
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError(f"{origin}: source escapes AROS root: {relative}")
    return path


def load_source_registry(registry_dir: Path, source_root: Path) -> Tuple[SourceDeclaration, ...]:
    """Validate declarations before reading any API source or writing output.

    Each .ini declares one source group. Tree scans expand into independent
    per-directory declarations; file subsets use exact names, never globs.
    """
    registry_dir = Path(registry_dir)
    source_root = Path(source_root)
    if not source_root.is_dir():
        raise FileNotFoundError(f"AROS source root unavailable: {source_root}")
    if not registry_dir.is_dir():
        raise FileNotFoundError(f"AutoDoc registry directory unavailable: {registry_dir}")
    if registry_dir.is_symlink():
        raise ValueError(f"AutoDoc registry directory is a symlink: {registry_dir}")

    sources = []
    outputs = {}
    source_files = {}
    root_selections = set()
    for config_file in sorted(registry_dir.glob("*.ini")):
        if config_file.is_symlink() or not config_file.is_file():
            raise ValueError(f"Invalid source registry entry: {config_file}")
        parser = configparser.ConfigParser(interpolation=None, strict=True)
        parser.optionxform = str
        with config_file.open("r", encoding="utf-8") as inp:
            parser.read_file(inp)
        if parser.sections() != ["source"] or parser.defaults():
            raise ValueError(f"{config_file}: expected exactly one [source] section")
        values = dict(parser.items("source", raw=True))
        if set(values) - _ALLOWED_KEYS or not {"kind", "path"}.issubset(values):
            raise ValueError(f"{config_file}: invalid or missing source keys")
        kind = values["kind"].strip()
        if kind not in _KINDS:
            raise ValueError(f"{config_file}: unsupported AutoDoc kind {kind!r}")
        rel = _relative_path(values["path"].strip(), config_file, "path")
        directory = _within_source(source_root, rel, config_file)
        # Source roots are selectors for existing scanner entrypoints. They
        # publish no pages themselves and may name absent optional targets,
        # matching the legacy scan-root behavior.
        if kind == "source_root":
            if not {"kind", "path", "role"}.issubset(values):
                raise ValueError(f"{config_file}: invalid source_root keys")
            role = values["role"].strip()
            if role not in ("library", "hidd", "shell", "apps"):
                raise ValueError(f"{config_file}: invalid source_root role {role!r}")
            extra = set(values) - {"kind", "path", "role"}
            filenames = names = None
            if extra:
                if role != "apps" or extra != {"files", "names"}:
                    raise ValueError(f"{config_file}: invalid source_root selection")
                filenames = tuple(value.strip() for value in values["files"].split(","))
                names = tuple(value.strip() for value in values["names"].split(","))
                if len(set(filenames)) != len(filenames) or len(set(names)) != len(names):
                    raise ValueError(f"{config_file}: duplicate application selection")
                for name in names:
                    if not _OUTPUT.fullmatch(name.lower()) or name.lower() == "index":
                        raise ValueError(f"{config_file}: invalid application name {name!r}")
                for filename in filenames:
                    _relative_path(filename, config_file, "files", allow_separator=False)
                    path = _within_source(source_root, rel / filename, config_file)
                    if not filename.endswith(".c") or not path.is_file():
                        raise ValueError(f"{config_file}: invalid application source {path}")
            key = (role, directory.resolve())
            if key in root_selections:
                raise ValueError(f"{config_file}: duplicate source_root {key}")
            root_selections.add(key)
            sources.append(SourceDeclaration(config_file, kind, directory,
                                             filenames, None, root_role=role, names=names))
            continue
        if "names" in values:
            raise ValueError(f"{config_file}: names requires an application source_root")
        if "role" in values:
            raise ValueError(f"{config_file}: role requires source_root kind")
        flags = {}
        for option in ("allow_empty", "allow_missing"):
            value = values.get(option, "false").strip()
            if value not in ("true", "false"):
                raise ValueError(f"{config_file}: invalid {option}: {value!r}")
            flags[option] = (value == "true")
        if kind not in ("library", "hidd") and any(
                option in values for option in flags):
            raise ValueError(f"{config_file}: optional source keys require library or hidd")
        if flags["allow_missing"] and not flags["allow_empty"]:
            raise ValueError(f"{config_file}: allow_missing requires allow_empty")
        if flags["allow_empty"] and "expected_symbols" in values:
            raise ValueError(f"{config_file}: allow_empty conflicts with expected_symbols")
        # Validate the selected mode before an optional missing directory is
        # skipped; otherwise an invalid files/tree selection could evade it.
        if flags["allow_missing"] and ("files" in values or
                values.get("scan", "directory").strip() != "directory"):
            raise ValueError(f"{config_file}: allow_missing requires directory scan")
        if not directory.is_dir():
            if flags["allow_missing"]:
                continue
            raise ValueError(f"{config_file}: missing source directory: {directory}")
        scan = values.get("scan", "files" if "files" in values else "directory").strip()
        if scan not in _SCANS:
            raise ValueError(f"{config_file}: unsupported scan {scan!r}")
        parser_format = values.get("format", "standard").strip()
        if parser_format not in ("standard", "legacy"):
            raise ValueError(f"{config_file}: unsupported parser format {parser_format!r}")
        if parser_format == "legacy" and (kind != "library" or scan != "files"):
            raise ValueError(f"{config_file}: legacy requires library/files selection")

        if flags["allow_missing"] and scan != "directory":
            raise ValueError(f"{config_file}: allow_missing requires directory scan")
        if scan == "tree":
            if "allow_empty" in values or "allow_missing" in values:
                raise ValueError(f"{config_file}: tree cannot use optional source keys")
            if kind == "shell":
                raise ValueError(f"{config_file}: shell tree scan is not supported")
            if set(values).intersection(("files", "output", "expected_symbols")):
                raise ValueError(f"{config_file}: tree cannot use files, output or expected_symbols")
            if values.get("group", "").strip() != "directory":
                raise ValueError(f"{config_file}: tree requires group = directory")
            raw_depth = values.get("depth", "").strip()
            if not raw_depth.isdecimal() or int(raw_depth) < 1:
                raise ValueError(f"{config_file}: tree requires a positive depth")
            prefix = values.get("output_prefix", "").strip()
            if not _OUTPUT.fullmatch(prefix):
                raise ValueError(f"{config_file}: invalid output_prefix {prefix!r}")
            depth = int(raw_depth)
            groups = {}
            frontier = [directory]
            for level in range(depth + 1):
                if not frontier:
                    break
                children = []
                for parent in frontier:
                    for path in sorted(parent.iterdir()):
                        if path.is_dir():
                            if path.is_symlink():
                                raise ValueError(f"{config_file}: symlinked tree directory: {path}")
                            if level < depth:
                                children.append(path)
                        elif path.is_file() and path.name.endswith(".c"):
                            groups.setdefault(parent, []).append(path.name)
                frontier = children
            if not groups:
                raise ValueError(f"{config_file}: tree has no source .c files")
            selections = []
            for parent in sorted(groups):
                relative = parent.relative_to(directory)
                suffix = "-".join(relative.parts) if relative.parts else directory.name
                selections.append((parent, tuple(groups[parent]), prefix + suffix, True))
        else:
            if set(values).intersection(("depth", "group", "output_prefix")):
                raise ValueError(f"{config_file}: {scan} cannot use tree options")
            if kind == "shell":
                if "output" in values or "expected_symbols" in values:
                    raise ValueError(f"{config_file}: shell cannot use output or expected_symbols")
            elif "output" not in values:
                raise ValueError(f"{config_file}: missing output")
            if scan == "files" and "files" not in values:
                raise ValueError(f"{config_file}: files scan requires files")
            if scan == "directory" and "files" in values:
                raise ValueError(f"{config_file}: directory scan cannot use files")
            if scan == "files":
                raw_names = values["files"].strip()
                if not raw_names:
                    raise ValueError(f"{config_file}: empty files list")
                names = tuple(name.strip() for name in raw_names.split(","))
            else:
                names = tuple(p.name for p in sorted(directory.glob("*.c")))
            output = values["output"].strip() if kind != "shell" else None
            selections = [(directory, names, output, False)]

        expected_symbols = None
        if "expected_symbols" in values:
            expected_symbols = tuple(value.strip() for value in
                                     values["expected_symbols"].split(","))
            if (not expected_symbols or
                    any(not symbol or "\n" in symbol or "\r" in symbol
                        for symbol in expected_symbols) or
                    len(set(expected_symbols)) != len(expected_symbols)):
                raise ValueError(f"{config_file}: invalid expected_symbols")

        for selected_dir, names, output, from_tree in selections:
            # Preserve the old directory-scanner semantics for optional
            # groups without weakening mandatory library/HIDD declarations.
            if not names and flags["allow_empty"] and scan == "directory":
                continue
            if kind != "shell":
                if not _OUTPUT.fullmatch(output):
                    raise ValueError(f"{config_file}: invalid output name {output!r}")
                if output in outputs:
                    raise ValueError(f"{config_file}: duplicate output {output!r} in {outputs[output]}")
                outputs[output] = config_file
            if not names or len(set(names)) != len(names):
                raise ValueError(f"{config_file}: missing or duplicate source filenames")
            for name in names:
                _relative_path(name, config_file, "files", allow_separator=False)
                if not name.endswith(".c"):
                    raise ValueError(f"{config_file}: expected .c filename: {name!r}")
                path = selected_dir / name
                if not path.is_file():
                    raise ValueError(f"{config_file}: missing source: {path}")
                normalized = path.resolve()
                if not normalized.is_relative_to(source_root.resolve()):
                    raise ValueError(f"{config_file}: source file escapes AROS root: {path}")
                if normalized in source_files:
                    raise ValueError(f"{config_file}: duplicate source {path}, registered by {source_files[normalized]}")
                source_files[normalized] = config_file
            filenames = names if scan in ("files", "tree") else None
            sources.append(SourceDeclaration(config_file, kind, selected_dir, filenames,
                                             output, expected_symbols, from_tree,
                                             parser_format, allow_empty=flags["allow_empty"]))
    return tuple(sources)
