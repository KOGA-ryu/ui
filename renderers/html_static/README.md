# HTML Static Renderer

This renderer is a plain structural shell generated from:

- `/Users/kogaryu/ui/specs/ui-grammar-dictionary.v0.yaml`
- `/Users/kogaryu/ui/specs/adapters/html.mapping.yaml`

## Scope

It renders only the current high-control grammar entries:

- `window`
- `workspace_shell`
- `activity_area`
- `sidebar`
- `editor_stack`
- `tab_group`
- `tab_bar`
- `tab`
- `utility_panel`
- `panel_tabs`
- `panel_tab`
- `toolbar`
- `status_bar`
- `command_palette`
- `modal`
- `popover`

## Constraints

- No JavaScript
- No framework code
- No product logic
- No visual theme polish
- Overlay entries exist as placeholders only

## Files

- `index.html`: static shell markup
- `styles.css`: minimal structural layout only

## Validation

Run:

```bash
/Users/kogaryu/ui/scripts/validate_ui_grammar_dictionary.py
/Users/kogaryu/ui/scripts/validate_ui_adapter_mapping.py
/Users/kogaryu/ui/scripts/validate_html_static_renderer.py
```
