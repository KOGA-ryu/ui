#!/usr/bin/env python3

import html
import json
import subprocess
import sys
from pathlib import Path


GRAMMAR_PATH = Path("/Users/kogaryu/ui/specs/ui-grammar-dictionary.v0.yaml")
ADAPTER_PATH = Path("/Users/kogaryu/ui/specs/adapters/html.mapping.yaml")
PLAN_PATH = Path("/Users/kogaryu/ui/specs/render_plans/html_static_shell.plan.yaml")
OUTPUT_DIR = Path("/Users/kogaryu/ui/renderers/html_static/generated")
INDEX_PATH = OUTPUT_DIR / "index.html"
CSS_PATH = OUTPUT_DIR / "styles.css"
README_PATH = OUTPUT_DIR / "README.md"
SELF_PATH = Path("/Users/kogaryu/ui/scripts/generate_html_static_renderer.py")

VOID_ATTRS = {"open"}
STRUCTURAL_CSS = """html,
body {
  margin: 0;
  height: 100%;
}

body {
  font-family: sans-serif;
}

[data-ui="window"] {
  display: grid;
  grid-template-rows: 1fr auto;
  min-height: 100vh;
}

[data-ui="workspace_shell"] {
  display: grid;
  grid-template-columns: 4rem 16rem 1fr;
  grid-template-rows: 1fr auto auto;
  min-height: 100vh;
}

[data-ui="activity_area"] {
  grid-column: 1;
  grid-row: 1 / span 2;
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  padding: 0.75rem;
  border-right: 1px solid #ccc;
}

[data-ui="sidebar"] {
  grid-column: 2;
  grid-row: 1;
  display: grid;
  grid-template-rows: auto 1fr;
  min-height: 0;
  border-right: 1px solid #ccc;
}

[data-ui="editor_stack"] {
  grid-column: 3;
  grid-row: 1;
  min-height: 0;
  display: block;
}

[data-ui="tab_group"] {
  display: grid;
  grid-template-rows: auto 1fr;
  min-height: 100%;
}

[data-ui="tab_bar"],
[data-ui="panel_tabs"],
[data-ui="toolbar"] {
  display: flex;
  gap: 0.5rem;
  align-items: center;
  padding: 0.5rem;
  border-bottom: 1px solid #ccc;
}

[data-ui="utility_panel"] {
  grid-column: 2 / span 2;
  grid-row: 2;
  display: grid;
  grid-template-rows: auto auto 1fr;
  min-height: 10rem;
  border-top: 1px solid #ccc;
}

[data-ui="status_bar"] {
  grid-column: 1 / span 3;
  grid-row: 3;
  display: flex;
  justify-content: space-between;
  gap: 1rem;
  padding: 0.5rem 0.75rem;
  border-top: 1px solid #ccc;
}

.placeholder-block {
  padding: 0.75rem;
}

.placeholder-block p {
  margin: 0 0 0.5rem;
}

[data-placeholder="true"] {
  display: block;
  margin: 0;
  padding: 0.75rem;
  border-top: 1px solid #ccc;
}

dialog[data-placeholder="true"] {
  position: static;
  width: auto;
  max-width: none;
  border: 1px solid #ccc;
}

button {
  font: inherit;
}
"""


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
    result = subprocess.run(
        ["ruby", "-e", ruby_program, str(path)],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def parse_required_attr(raw):
    if "=" not in raw:
        return raw, None
    key, value = raw.split("=", 1)
    return key, value.strip('"')


def load_indexes():
    grammar = load_yaml(GRAMMAR_PATH)
    adapter = load_yaml(ADAPTER_PATH)
    plan = load_yaml(PLAN_PATH)

    grammar_entries = {}
    for entry in grammar.get("entries", []):
        if isinstance(entry, dict) and isinstance(entry.get("id"), str):
            grammar_entries[entry["id"]] = entry

    adapter_entries = {}
    for mapping in adapter.get("component_mappings", []):
        if isinstance(mapping, dict) and isinstance(mapping.get("grammar_id"), str):
            adapter_entries[mapping["grammar_id"]] = mapping

    return grammar_entries, adapter_entries, plan


def validate_plan_node(node, grammar_entries, adapter_entries, errors):
    node_id = node.get("id")
    if node_id not in grammar_entries:
        errors.append(f"[plan.{node_id or 'unknown'}] grammar id does not exist")
        return
    if node_id not in adapter_entries:
        errors.append(f"[plan.{node_id}] html adapter mapping does not exist")
        return
    for child in node.get("children", []):
        if not isinstance(child, dict):
            errors.append(f"[plan.{node_id}] child node must be a mapping")
            continue
        validate_plan_node(child, grammar_entries, adapter_entries, errors)


def validate_plan(plan, grammar_entries, adapter_entries):
    errors = []
    root = plan.get("root")
    if not isinstance(root, dict):
        errors.append("[plan.root] root must exist and be a mapping")
    else:
        validate_plan_node(root, grammar_entries, adapter_entries, errors)

    overlays = plan.get("overlays", [])
    if not isinstance(overlays, list):
        errors.append("[plan.overlays] overlays must be a list")
    else:
        for overlay in overlays:
            if not isinstance(overlay, dict):
                errors.append("[plan.overlays] overlay node must be a mapping")
                continue
            validate_plan_node(overlay, grammar_entries, adapter_entries, errors)
    return errors


def mapping_attributes(node, mapping):
    attributes = {}
    for raw in mapping.get("required_attributes", []):
        key, value = parse_required_attr(raw)
        if key == "data-ui":
            attributes[key] = node["id"]
        elif key == "aria-label":
            attributes[key] = node.get("aria_label") or humanize(node["id"])
        elif key == "aria-labelledby":
            attributes[key] = node.get("aria_labelledby_id") or f"{node['id']}-title"
        elif value is None:
            continue
        else:
            attributes[key] = value

    state_names = [name for name, enabled in node.get("state", {}).items() if enabled]
    if state_names:
        attributes["data-state"] = " ".join(state_names)

    for state_name in state_names:
        mapped = mapping.get("state_mapping", {}).get(state_name)
        if not mapped:
            continue
        key, value = parse_required_attr(mapped)
        if value is None:
            attributes[key] = None
        else:
            attributes[key] = value

    if "aria_controls" in node:
        attributes["aria-controls"] = node["aria_controls"]

    if node.get("placeholder"):
        attributes["data-placeholder"] = "true"

    return attributes


def humanize(identifier):
    return identifier.replace("_", " ").title()


def render_attrs(attributes):
    rendered = []
    for key in sorted(attributes.keys()):
        value = attributes[key]
        if value is None and key in VOID_ATTRS:
            rendered.append(key)
        elif value is None:
            continue
        else:
            rendered.append(f'{key}="{html.escape(str(value), quote=True)}"')
    return " ".join(rendered)


def placeholder_block(block, indent):
    attrs = ['class="placeholder-block"']
    if block.get("id"):
        attrs.append(f'id="{html.escape(block["id"], quote=True)}"')
    lines = [f'{" " * indent}<div {" ".join(attrs)}>']
    for text in block.get("lines", []):
        lines.append(f'{" " * (indent + 2)}<p>{html.escape(text)}</p>')
    lines.append(f'{" " * indent}</div>')
    return lines


def render_inline_controls(node, indent):
    lines = []
    for label in node.get("controls", []):
        lines.append(f'{" " * indent}<button type="button">{html.escape(label)}</button>')
    return lines


def render_status_content(node, indent):
    lines = []
    for item in node.get("text_items", []):
        lines.append(f'{" " * indent}<span>{html.escape(item)}</span>')
    lines.extend(render_inline_controls(node, indent))
    return lines


def render_overlay_placeholder(node, indent):
    lines = []
    heading = node.get("heading")
    if heading:
        heading_id = node.get("aria_labelledby_id") or f"{node['id']}-title"
        lines.append(f'{" " * indent}<h2 id="{html.escape(heading_id, quote=True)}">{html.escape(heading)}</h2>')
    for text in node.get("placeholder_lines", []):
        lines.append(f'{" " * indent}<p>{html.escape(text)}</p>')
    return lines


def render_node(node, grammar_entries, adapter_entries, indent=0):
    mapping = adapter_entries[node["id"]]
    grammar_entry = grammar_entries[node["id"]]
    tag = mapping["target_element"]
    attrs = mapping_attributes(node, mapping)
    lines = [f'{" " * indent}<{tag} {render_attrs(attrs)}>']

    if node["id"] in {"activity_area", "toolbar"}:
        lines.extend(render_inline_controls(node, indent + 2))
    elif node["id"] == "status_bar":
        lines.extend(render_status_content(node, indent + 2))
    elif node.get("placeholder"):
        lines.extend(render_overlay_placeholder(node, indent + 2))
    elif grammar_entry["kind"] == "item":
        label = node.get("label") or humanize(node["id"])
        lines.append(f'{" " * (indent + 2)}{html.escape(label)}')

    for child in node.get("children", []):
        lines.extend(render_node(child, grammar_entries, adapter_entries, indent + 2))

    for block in node.get("placeholder_blocks", []):
        lines.extend(placeholder_block(block, indent + 2))

    lines.append(f'{" " * indent}</{tag}>')
    return lines


def render_document(grammar_entries, adapter_entries, plan):
    root = plan["root"]
    overlays = plan.get("overlays", [])

    body_lines = render_node(root, grammar_entries, adapter_entries, indent=4)
    html_lines = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "  <head>",
        '    <meta charset="utf-8">',
        '    <meta name="viewport" content="width=device-width, initial-scale=1">',
        "    <title>UI Grammar Static Shell Generated</title>",
        '    <link rel="stylesheet" href="styles.css">',
        "  </head>",
        "  <body>",
    ]
    html_lines.extend(body_lines[:-1])
    for overlay in overlays:
        html_lines.extend(render_node(overlay, grammar_entries, adapter_entries, indent=6))
    html_lines.append(body_lines[-1])
    html_lines.extend(["  </body>", "</html>"])
    return "\n".join(html_lines) + "\n"


def render_readme():
    return """# Generated HTML Static Renderer

This directory is generated by:

- `/Users/kogaryu/ui/scripts/generate_html_static_renderer.py`

Using:

- `/Users/kogaryu/ui/specs/ui-grammar-dictionary.v0.yaml`
- `/Users/kogaryu/ui/specs/adapters/html.mapping.yaml`
- `/Users/kogaryu/ui/specs/render_plans/html_static_shell.plan.yaml`

## Notes

- Deterministic static shell output only
- No JavaScript
- No framework code
- No theme polish
- Overlay entries remain placeholders

Regenerate with:

```bash
/Users/kogaryu/ui/scripts/generate_html_static_renderer.py
```
"""


def main():
    grammar_entries, adapter_entries, plan = load_indexes()
    errors = validate_plan(plan, grammar_entries, adapter_entries)
    if errors:
        print(f"FAIL: {len(errors)} issue(s)")
        for error in errors:
            print(error)
        return 1

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    INDEX_PATH.write_text(render_document(grammar_entries, adapter_entries, plan), encoding="utf-8")
    CSS_PATH.write_text(STRUCTURAL_CSS, encoding="utf-8")
    README_PATH.write_text(render_readme(), encoding="utf-8")
    print(f"PASS: generated renderer at {OUTPUT_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
