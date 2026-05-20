#!/usr/bin/env python3

import json
import subprocess
import sys
from pathlib import Path


DEFAULT_GRAMMAR_PATH = Path("/Users/kogaryu/ui/specs/ui-grammar-dictionary.v0.yaml")
DEFAULT_ADAPTER_DIR = Path("/Users/kogaryu/ui/specs/adapters")
ALLOWED_TARGET_KINDS = {
    "html": {
        "semantic_element",
        "generic_container",
        "overlay_surface",
        "collection_item",
        "control_strip",
        "control_item",
    },
    "tauri": {
        "semantic_element",
        "generic_container",
        "overlay_surface",
        "collection_item",
        "control_strip",
        "control_item",
    },
    "qt_widgets": {
        "widget_class",
        "layout_container",
        "dialog_surface",
        "tab_container",
        "tool_widget",
        "item_widget",
    },
    "qt_qml": {
        "qml_type",
        "qml_container",
        "qml_overlay",
        "qml_tab_container",
        "qml_tooling",
        "qml_item",
    },
}
INTERACTIVE_KINDS = {"control", "item", "overlay"}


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


def add_error(errors, adapter_path, field, message, grammar_id=None):
    errors.append((adapter_path, grammar_id, field, message))


def format_error(error):
    adapter_path, grammar_id, field, message = error
    prefix = f"[{adapter_path.name}"
    if grammar_id:
      prefix += f":{grammar_id}.{field}]"
    else:
      prefix += f":{field}]"
    return f"{prefix} {message}"


def load_grammar_index(grammar_path: Path):
    data = load_yaml(grammar_path)
    entries = data.get("entries", [])
    entry_index = {}
    for entry in entries:
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            entry_index[entry["id"]] = entry
    return entry_index


def validate_adapter(grammar_index, adapter_path: Path):
    errors = []

    try:
        data = load_yaml(adapter_path)
    except Exception as exc:
        add_error(errors, adapter_path, "yaml.parse", str(exc))
        return errors

    if not isinstance(data, dict):
        add_error(errors, adapter_path, "document", "top-level YAML value must be a mapping")
        return errors

    meta = data.get("meta")
    if not isinstance(meta, dict):
        add_error(errors, adapter_path, "meta", "must exist and be a mapping")
        return errors

    target = meta.get("target")
    if target not in ALLOWED_TARGET_KINDS:
        add_error(
            errors,
            adapter_path,
            "meta.target",
            f"unknown target: {target}",
        )
        return errors

    allowed_target_kinds = ALLOWED_TARGET_KINDS[target]
    component_mappings = data.get("component_mappings")
    if not isinstance(component_mappings, list):
        add_error(
            errors,
            adapter_path,
            "component_mappings",
            "must exist and be a list",
        )
        return errors

    seen_grammar_ids = set()
    for index, mapping in enumerate(component_mappings):
        if not isinstance(mapping, dict):
            add_error(
                errors,
                adapter_path,
                "component_mappings",
                f"item at index {index} must be a mapping",
            )
            continue

        grammar_id = mapping.get("grammar_id")
        entry = grammar_index.get(grammar_id)

        if not isinstance(grammar_id, str):
            add_error(
                errors,
                adapter_path,
                "grammar_id",
                "must exist and be a string",
                grammar_id=f"mapping_{index}",
            )
            continue

        if grammar_id in seen_grammar_ids:
            add_error(
                errors,
                adapter_path,
                "grammar_id",
                "duplicate grammar mapping",
                grammar_id=grammar_id,
            )
        seen_grammar_ids.add(grammar_id)

        if entry is None:
            add_error(
                errors,
                adapter_path,
                "grammar_id",
                "does not exist in ui grammar dictionary",
                grammar_id=grammar_id,
            )
            continue

        target_kind = mapping.get("target_kind")
        if target_kind not in allowed_target_kinds:
            add_error(
                errors,
                adapter_path,
                "target_kind",
                f"unknown target kind for {target}: {target_kind}",
                grammar_id=grammar_id,
            )

        state_mapping = mapping.get("state_mapping", {})
        if state_mapping is None:
            state_mapping = {}
        if not isinstance(state_mapping, dict):
            add_error(
                errors,
                adapter_path,
                "state_mapping",
                "must be a mapping when present",
                grammar_id=grammar_id,
            )
        else:
            valid_states = set(entry.get("states", []))
            for state_name in state_mapping.keys():
                if state_name not in valid_states:
                    add_error(
                        errors,
                        adapter_path,
                        "state_mapping",
                        f"mapped state does not exist on grammar entry: {state_name}",
                        grammar_id=grammar_id,
                    )

        action_mapping = mapping.get("action_mapping", {})
        if action_mapping is None:
            action_mapping = {}
        if not isinstance(action_mapping, dict):
            add_error(
                errors,
                adapter_path,
                "action_mapping",
                "must be a mapping when present",
                grammar_id=grammar_id,
            )
        else:
            valid_actions = set(entry.get("actions", []))
            for action_name in action_mapping.keys():
                if action_name not in valid_actions:
                    add_error(
                        errors,
                        adapter_path,
                        "action_mapping",
                        f"mapped action does not exist on grammar entry: {action_name}",
                        grammar_id=grammar_id,
                    )

        required_attributes = mapping.get("required_attributes")
        grammar_is_interactive = entry.get("kind") in INTERACTIVE_KINDS or bool(entry.get("actions"))
        if grammar_is_interactive:
            if not isinstance(required_attributes, list) or not required_attributes:
                add_error(
                    errors,
                    adapter_path,
                    "required_attributes",
                    "must be a non-empty list for interactive/control entries",
                    grammar_id=grammar_id,
                )

    if "panel_tabs" in grammar_index:
        panel_tabs_mapping = next(
            (m for m in component_mappings if isinstance(m, dict) and m.get("grammar_id") == "panel_tabs"),
            None,
        )
        panel_tab_mapping = next(
            (m for m in component_mappings if isinstance(m, dict) and m.get("grammar_id") == "panel_tab"),
            None,
        )
        tab_mapping = next(
            (m for m in component_mappings if isinstance(m, dict) and m.get("grammar_id") == "tab"),
            None,
        )

        if panel_tabs_mapping is not None and tab_mapping is not None:
            if (
                panel_tabs_mapping.get("target_kind") == tab_mapping.get("target_kind")
                and panel_tabs_mapping.get("target_element") == tab_mapping.get("target_element")
            ):
                add_error(
                    errors,
                    adapter_path,
                    "panel_tab_separation",
                    "panel_tabs should not map identically to editor tab_bar/tab semantics",
                    grammar_id="panel_tabs",
                )

        if panel_tab_mapping is not None and tab_mapping is not None:
            if (
                panel_tab_mapping.get("target_kind") == tab_mapping.get("target_kind")
                and panel_tab_mapping.get("target_element") == tab_mapping.get("target_element")
                and panel_tab_mapping.get("action_mapping") == tab_mapping.get("action_mapping")
            ):
                add_error(
                    errors,
                    adapter_path,
                    "panel_tab_separation",
                    "panel_tab should remain behaviorally distinct from tab",
                    grammar_id="panel_tab",
                )

    return errors


def main():
    adapter_paths = [Path(arg) for arg in sys.argv[1:]]
    if not adapter_paths:
        adapter_paths = sorted(DEFAULT_ADAPTER_DIR.glob("*.mapping.yaml"))

    try:
        grammar_index = load_grammar_index(DEFAULT_GRAMMAR_PATH)
    except Exception as exc:
        print("FAIL: 1 issue")
        print(f"[grammar.load] {exc}")
        return 1

    all_errors = []
    for adapter_path in adapter_paths:
        all_errors.extend(validate_adapter(grammar_index, adapter_path))

    if all_errors:
        print(f"FAIL: {len(all_errors)} issue(s)")
        for error in all_errors:
            print(format_error(error))
        return 1

    if len(adapter_paths) == 1:
        print(f"PASS: {adapter_paths[0]}")
    else:
        print(f"PASS: validated {len(adapter_paths)} adapter mapping files")
    return 0


if __name__ == "__main__":
    sys.exit(main())
