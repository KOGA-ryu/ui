#!/usr/bin/env python3

import sys
from html.parser import HTMLParser
from pathlib import Path


HAND_HTML = Path("/Users/kogaryu/ui/renderers/html_static/index.html")
HAND_CSS = Path("/Users/kogaryu/ui/renderers/html_static/styles.css")
GEN_HTML = Path("/Users/kogaryu/ui/renderers/html_static/generated/index.html")
GEN_CSS = Path("/Users/kogaryu/ui/renderers/html_static/generated/styles.css")

HIGH_CONTROL_IDS = [
    "window",
    "workspace_shell",
    "activity_area",
    "sidebar",
    "editor_stack",
    "tab_group",
    "tab_bar",
    "tab",
    "utility_panel",
    "panel_tabs",
    "panel_tab",
    "toolbar",
    "status_bar",
    "command_palette",
    "modal",
    "popover",
]
PLACEHOLDER_IDS = {"command_palette", "modal", "popover"}


class Node:
    def __init__(self, data_ui):
        self.data_ui = data_ui
        self.children = []


class RendererParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.document_root = Node("__document__")
        self.structural_stack = [self.document_root]
        self.tag_stack = []
        self.data_ui_sequence = []
        self.placeholder_flags = {}

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        data_ui = attrs_dict.get("data-ui")

        if data_ui:
            node = Node(data_ui)
            self.structural_stack[-1].children.append(node)
            self.structural_stack.append(node)
            self.data_ui_sequence.append(data_ui)
            if data_ui in PLACEHOLDER_IDS:
                self.placeholder_flags[data_ui] = attrs_dict.get("data-placeholder") == "true"
            self.tag_stack.append({"tag": tag, "has_data_ui": True})
        else:
            self.tag_stack.append({"tag": tag, "has_data_ui": False})

    def handle_endtag(self, tag):
        if not self.tag_stack:
            return
        token = self.tag_stack.pop()
        if token["has_data_ui"] and len(self.structural_stack) > 1:
            self.structural_stack.pop()


def parse_renderer(path):
    parser = RendererParser()
    parser.feed(path.read_text(encoding="utf-8"))
    return parser


def flatten_ids(node):
    ids = []
    for child in node.children:
        ids.append(child.data_ui)
        ids.extend(flatten_ids(child))
    return ids


def count_ids(items):
    counts = {}
    for item in items:
        counts[item] = counts.get(item, 0) + 1
    return counts


def render_tree(node, indent=0):
    lines = []
    for child in node.children:
        lines.append(f'{" " * indent}{child.data_ui}')
        lines.extend(render_tree(child, indent + 2))
    return lines


def subtree_after(source, marker):
    if marker not in source:
        return ""
    return source.split(marker, 1)[1]


def extract_first_block(source, marker, closing_tag):
    tail = subtree_after(source, marker)
    if not tail:
        return ""
    return tail.split(closing_tag, 1)[0]


def validate_single_renderer(name, parser, source, errors):
    present = set(parser.data_ui_sequence)
    required = set(HIGH_CONTROL_IDS)

    for required_id in HIGH_CONTROL_IDS:
        if required_id not in present:
            errors.append(f"[{name}] missing required data-ui: {required_id}")

    unknown = sorted(present.difference(required))
    for unknown_id in unknown:
        errors.append(f"[{name}] unknown data-ui id: {unknown_id}")

    try:
        window_index = parser.data_ui_sequence.index("window")
        workspace_shell_index = parser.data_ui_sequence.index("workspace_shell")
        editor_stack_index = parser.data_ui_sequence.index("editor_stack")
        if not (window_index < workspace_shell_index < editor_stack_index):
            errors.append(f"[{name}] shell chain order is invalid: window -> workspace_shell -> editor_stack")
    except ValueError:
        pass

    panel_tabs_block = extract_first_block(source, 'data-ui="panel_tabs"', "</div>")
    if panel_tabs_block:
        if 'data-ui="panel_tab"' not in panel_tabs_block:
            errors.append(f"[{name}] panel_tabs must contain panel_tab")
        if 'data-ui="tab"' in panel_tabs_block:
            errors.append(f"[{name}] panel_tabs must not contain tab")

    tab_bar_block = extract_first_block(source, 'data-ui="tab_bar"', "</div>")
    if tab_bar_block and 'data-ui="tab"' not in tab_bar_block:
        errors.append(f"[{name}] tab_bar must contain tab")

    for placeholder_id in PLACEHOLDER_IDS:
        if parser.placeholder_flags.get(placeholder_id) is not True:
            errors.append(f'[{name}] {placeholder_id} must exist as placeholder with data-placeholder="true"')


def compare_renderers(hand_parser, gen_parser, errors):
    hand_ids = flatten_ids(hand_parser.document_root)
    gen_ids = flatten_ids(gen_parser.document_root)

    hand_set = set(hand_ids)
    gen_set = set(gen_ids)
    if hand_set != gen_set:
        missing_from_generated = sorted(hand_set.difference(gen_set))
        missing_from_hand = sorted(gen_set.difference(hand_set))
        if missing_from_generated:
            errors.append(
                "[golden-diff] generated renderer is missing data-ui ids present in hand-authored renderer: "
                + ", ".join(missing_from_generated)
            )
        if missing_from_hand:
            errors.append(
                "[golden-diff] generated renderer has extra data-ui ids not present in hand-authored renderer: "
                + ", ".join(missing_from_hand)
            )

    hand_counts = count_ids(hand_ids)
    gen_counts = count_ids(gen_ids)
    if hand_counts != gen_counts:
        all_ids = sorted(set(hand_counts) | set(gen_counts))
        for data_ui in all_ids:
            if hand_counts.get(data_ui, 0) != gen_counts.get(data_ui, 0):
                errors.append(
                    f"[golden-diff] count mismatch for {data_ui}: hand-authored={hand_counts.get(data_ui, 0)} generated={gen_counts.get(data_ui, 0)}"
                )

    hand_tree = render_tree(hand_parser.document_root)
    gen_tree = render_tree(gen_parser.document_root)
    if hand_tree != gen_tree:
        errors.append("[golden-diff] normalized data-ui tree differs between hand-authored and generated renderers")
        errors.append("[golden-diff] hand-authored tree:")
        errors.extend([f"  {line}" for line in hand_tree])
        errors.append("[golden-diff] generated tree:")
        errors.extend([f"  {line}" for line in gen_tree])


def validate():
    errors = []

    for path in (HAND_HTML, HAND_CSS, GEN_HTML, GEN_CSS):
        if not path.exists():
            errors.append(f"[files] missing file: {path}")

    if errors:
        return errors

    hand_source = HAND_HTML.read_text(encoding="utf-8")
    gen_source = GEN_HTML.read_text(encoding="utf-8")
    hand_parser = parse_renderer(HAND_HTML)
    gen_parser = parse_renderer(GEN_HTML)

    validate_single_renderer("hand-authored", hand_parser, hand_source, errors)
    validate_single_renderer("generated", gen_parser, gen_source, errors)
    compare_renderers(hand_parser, gen_parser, errors)

    return errors


def main():
    errors = validate()
    if errors:
        print(f"FAIL: {len(errors)} issue(s)")
        for error in errors:
            print(error)
        return 1

    print("PASS: hand-authored and generated static renderers match on structural contract signals")
    return 0


if __name__ == "__main__":
    sys.exit(main())
