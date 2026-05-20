#!/usr/bin/env python3

import json
import re
import subprocess
import sys
from pathlib import Path


DEFAULT_SPEC_PATH = Path("/Users/kogaryu/ui/specs/ui-grammar-dictionary.v0.yaml")
SNAKE_CASE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
CONTRACT_FIELDS = {
    "forbidden_children",
    "focus_contract",
    "keyboard_contract",
    "resize_contract",
    "persistence_contract",
    "test_contract",
}


def load_yaml(path: Path):
    try:
        import yaml  # type: ignore

        with path.open("r", encoding="utf-8") as handle:
            return yaml.safe_load(handle)
    except ModuleNotFoundError:
        return load_yaml_with_ruby(path)


def load_yaml_with_ruby(path: Path):
    ruby_program = """
require "yaml"
require "json"
print JSON.generate(YAML.load_file(ARGV[0]))
"""
    try:
        result = subprocess.run(
            ["ruby", "-e", ruby_program, str(path)],
            check=True,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("PyYAML is unavailable and Ruby is not installed") from exc
    except subprocess.CalledProcessError as exc:
        stderr = exc.stderr.strip()
        raise RuntimeError(stderr or "Ruby YAML parser failed") from exc
    return json.loads(result.stdout)


def add_error(errors, field, message, entry_id=None):
    if entry_id:
        errors.append((entry_id, field, message))
    else:
        errors.append((None, field, message))


def stringify_error(error):
    entry_id, field, message = error
    if entry_id is None:
        return f"[{field}] {message}"
    return f"[{entry_id}.{field}] {message}"


def is_non_empty_list(value):
    return isinstance(value, list) and len(value) > 0


def validate(data):
    errors = []

    if not isinstance(data, dict):
        add_error(errors, "document", "top-level YAML value must be a mapping")
        return errors

    meta = data.get("meta")
    if not isinstance(meta, dict):
        add_error(errors, "meta", "must exist and be a mapping")
    elif not meta.get("version"):
        add_error(errors, "meta.version", "must exist and be non-empty")

    entry_schema = data.get("entry_schema")
    if not isinstance(entry_schema, dict):
        add_error(errors, "entry_schema", "must exist and be a mapping")
        required_fields = []
    else:
        required_fields = entry_schema.get("required_fields")
        if not is_non_empty_list(required_fields):
            add_error(
                errors,
                "entry_schema.required_fields",
                "must exist and contain at least one field name",
            )
            required_fields = []

    taxonomy = data.get("taxonomy", {})
    taxonomy_groups = set(taxonomy.get("groups", [])) if isinstance(taxonomy, dict) else set()
    taxonomy_kinds = set(taxonomy.get("kinds", [])) if isinstance(taxonomy, dict) else set()
    verbs = data.get("verbs", {})
    valid_actions = set(verbs.get("primary", [])) if isinstance(verbs, dict) else set()
    modifiers = data.get("modifiers", {})
    valid_states = set()
    if isinstance(modifiers, dict):
        for bucket in (
            "common_states",
            "workspace_states",
            "disclosure_states",
            "layout_states",
            "process_states",
            "density_modes",
        ):
            valid_states.update(modifiers.get(bucket, []))

    slots = data.get("slots", {})
    slot_namespaces = set(slots.keys()) if isinstance(slots, dict) else set()
    atoms = data.get("atoms", {})
    atom_ids = set(atoms.get("ids", [])) if isinstance(atoms, dict) else set()
    entries = data.get("entries", [])
    if not isinstance(entries, list):
        add_error(errors, "entries", "must exist and be a list")
        return errors

    entry_ids = []
    seen_ids = set()
    duplicate_ids = set()
    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            add_error(errors, "entries", f"item at index {index} must be a mapping")
            continue
        entry_id = entry.get("id")
        if isinstance(entry_id, str):
            entry_ids.append(entry_id)
            if entry_id in seen_ids:
                duplicate_ids.add(entry_id)
            seen_ids.add(entry_id)
        else:
            add_error(errors, "id", "must exist and be a string", entry_id=f"entry_{index}")

    for duplicate_id in sorted(duplicate_ids):
        add_error(errors, "id", "duplicate entry id", entry_id=duplicate_id)

    valid_child_refs = set(entry_ids) | atom_ids
    valid_parent_roots = set(entry_ids) | atom_ids | slot_namespaces | {"any"}

    for index, entry in enumerate(entries):
        if not isinstance(entry, dict):
            continue

        entry_id = entry.get("id")
        entry_label = entry_id if isinstance(entry_id, str) else f"entry_{index}"

        for field in required_fields:
            if field not in entry:
                add_error(errors, field, "missing required field", entry_id=entry_label)

        if not isinstance(entry_id, str):
            continue

        if not SNAKE_CASE_RE.fullmatch(entry_id):
            add_error(errors, "id", "must be lowercase snake_case", entry_id=entry_id)

        group = entry.get("group")
        if group not in taxonomy_groups:
            add_error(errors, "group", f"unknown group: {group}", entry_id=entry_id)

        kind = entry.get("kind")
        if kind not in taxonomy_kinds:
            add_error(errors, "kind", f"unknown kind: {kind}", entry_id=entry_id)

        for action in entry.get("actions", []):
            if action not in valid_actions:
                add_error(
                    errors,
                    "actions",
                    f"unknown action: {action}",
                    entry_id=entry_id,
                )

        for state in entry.get("states", []):
            if state not in valid_states:
                add_error(
                    errors,
                    "states",
                    f"unknown state: {state}",
                    entry_id=entry_id,
                )

        for child in entry.get("allowed_children", []):
            if child not in valid_child_refs:
                add_error(
                    errors,
                    "allowed_children",
                    f"unresolved child reference: {child}",
                    entry_id=entry_id,
                )

        for child in entry.get("forbidden_children", []):
            if child not in valid_child_refs:
                add_error(
                    errors,
                    "forbidden_children",
                    f"unresolved child reference: {child}",
                    entry_id=entry_id,
                )

        for slot in entry.get("parent_slots", []):
            if slot == "any":
                continue
            if not isinstance(slot, str) or slot == "":
                add_error(
                    errors,
                    "parent_slots",
                    f"invalid slot reference: {slot}",
                    entry_id=entry_id,
                )
                continue
            root = slot.split(".", 1)[0]
            if root not in valid_parent_roots:
                add_error(
                    errors,
                    "parent_slots",
                    f"unresolved parent slot root: {slot}",
                    entry_id=entry_id,
                )

        if CONTRACT_FIELDS.intersection(entry.keys()):
            test_contract = entry.get("test_contract")
            if not is_non_empty_list(test_contract):
                add_error(
                    errors,
                    "test_contract",
                    "must be a non-empty list when contract fields are present",
                    entry_id=entry_id,
                )

    entries_by_id = {
        entry["id"]: entry for entry in entries if isinstance(entry, dict) and isinstance(entry.get("id"), str)
    }

    panel_tabs = entries_by_id.get("panel_tabs")
    panel_tab = entries_by_id.get("panel_tab")
    tab = entries_by_id.get("tab")

    if panel_tabs is None:
        add_error(errors, "entries", "missing required entry: panel_tabs")
    else:
        allowed_children = panel_tabs.get("allowed_children", [])
        if "panel_tab" not in allowed_children:
            add_error(
                errors,
                "allowed_children",
                "panel_tabs must allow panel_tab",
                entry_id="panel_tabs",
            )
        if "tab" in allowed_children:
            add_error(
                errors,
                "allowed_children",
                "panel_tabs must not allow tab",
                entry_id="panel_tabs",
            )

    if panel_tab is None:
        add_error(errors, "entries", "missing required entry: panel_tab")
    else:
        parent_slots = panel_tab.get("parent_slots", [])
        if "panel_tabs" not in parent_slots:
            add_error(
                errors,
                "parent_slots",
                "panel_tab must use panel_tabs as a parent",
                entry_id="panel_tab",
            )
        if "tab_bar" in parent_slots:
            add_error(
                errors,
                "parent_slots",
                "panel_tab must not use tab_bar as a parent",
                entry_id="panel_tab",
            )

    if tab is None:
        add_error(errors, "entries", "missing required entry: tab")
    else:
        if "panel_tabs" in tab.get("parent_slots", []):
            add_error(
                errors,
                "parent_slots",
                "tab must not use panel_tabs as a parent",
                entry_id="tab",
            )

    return errors


def main():
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SPEC_PATH

    try:
        data = load_yaml(path)
    except Exception as exc:
        print("FAIL: 1 issue")
        print(f"[yaml.parse] {exc}")
        return 1

    errors = validate(data)
    if errors:
        print(f"FAIL: {len(errors)} issue(s)")
        for error in errors:
            print(stringify_error(error))
        return 1

    print(f"PASS: {path}")
    print(f"Validated {len(data.get('entries', []))} entries with 0 issues.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
