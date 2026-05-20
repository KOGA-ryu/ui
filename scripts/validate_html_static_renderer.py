#!/usr/bin/env python3

import sys
from html.parser import HTMLParser
from pathlib import Path


INDEX_PATH = Path("/Users/kogaryu/ui/renderers/html_static/index.html")
CSS_PATH = Path("/Users/kogaryu/ui/renderers/html_static/styles.css")
REQUIRED_IDS = [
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


class RendererParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.data_ui_sequence = []
        self.tag_stack = []
        self.panel_tabs_depths = []
        self.tab_bar_depths = []
        self.placeholder_flags = {}

    def handle_starttag(self, tag, attrs):
        attrs_dict = dict(attrs)
        self.tag_stack.append((tag, attrs_dict))
        data_ui = attrs_dict.get("data-ui")
        if data_ui:
            self.data_ui_sequence.append(data_ui)
            if data_ui == "panel_tabs":
                self.panel_tabs_depths.append(len(self.tag_stack))
            elif data_ui == "tab_bar":
                self.tab_bar_depths.append(len(self.tag_stack))
            elif data_ui in PLACEHOLDER_IDS:
                self.placeholder_flags[data_ui] = attrs_dict.get("data-placeholder") == "true"

    def handle_endtag(self, tag):
        if self.tag_stack:
            self.tag_stack.pop()


def validate():
    errors = []

    if not INDEX_PATH.exists():
        errors.append(f"[index.html] missing file: {INDEX_PATH}")
        return errors

    if not CSS_PATH.exists():
        errors.append(f"[styles.css] missing file: {CSS_PATH}")

    source = INDEX_PATH.read_text(encoding="utf-8")
    parser = RendererParser()
    parser.feed(source)

    present = set(parser.data_ui_sequence)
    for required_id in REQUIRED_IDS:
        if required_id not in present:
            errors.append(f"[data-ui] missing required component: {required_id}")

    unknown_ids = sorted(present.difference(REQUIRED_IDS))
    for unknown_id in unknown_ids:
        errors.append(f"[data-ui] unknown component id used: {unknown_id}")

    try:
        window_index = parser.data_ui_sequence.index("window")
        workspace_shell_index = parser.data_ui_sequence.index("workspace_shell")
        editor_stack_index = parser.data_ui_sequence.index("editor_stack")
        if not (window_index < workspace_shell_index < editor_stack_index):
            errors.append("[source-order] required shell chain is not in source order: window -> workspace_shell -> editor_stack")
    except ValueError:
        pass

    if 'data-ui="panel_tabs"' in source:
        panel_tabs_block = source.split('data-ui="panel_tabs"', 1)[1].split("</div>", 1)[0]
        if 'data-ui="panel_tab"' not in panel_tabs_block:
            errors.append("[panel_tabs] must contain panel_tab")
        if 'data-ui="tab"' in panel_tabs_block:
            errors.append("[panel_tabs] must not contain tab")

    if 'data-ui="tab_bar"' in source:
        tab_bar_block = source.split('data-ui="tab_bar"', 1)[1].split("</div>", 1)[0]
        if 'data-ui="tab"' not in tab_bar_block:
            errors.append("[tab_bar] must contain tab")

    for placeholder_id in PLACEHOLDER_IDS:
        if parser.placeholder_flags.get(placeholder_id) is not True:
            errors.append(f"[{placeholder_id}] must exist as a placeholder with data-placeholder=\"true\"")

    return errors


def main():
    errors = validate()
    if errors:
        print(f"FAIL: {len(errors)} issue(s)")
        for error in errors:
            print(error)
        return 1

    print(f"PASS: {INDEX_PATH}")
    print(f"Validated static renderer with {len(REQUIRED_IDS)} required data-ui components.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
