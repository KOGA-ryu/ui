#!/usr/bin/env bash

set -euo pipefail

run_step() {
  local label="$1"
  shift
  printf '\n==> %s\n' "$label"
  "$@"
}

run_step "Generate HTML static renderer" \
  /Users/kogaryu/ui/scripts/generate_html_static_renderer.py

run_step "Validate UI grammar dictionary" \
  /Users/kogaryu/ui/scripts/validate_ui_grammar_dictionary.py

run_step "Validate UI adapter mappings" \
  /Users/kogaryu/ui/scripts/validate_ui_adapter_mapping.py

run_step "Validate hand-authored HTML static renderer" \
  /Users/kogaryu/ui/scripts/validate_html_static_renderer.py

run_step "Validate generated HTML static renderer" \
  /Users/kogaryu/ui/scripts/validate_html_static_generated_renderer.py

run_step "Check golden diff between hand-authored and generated renderers" \
  /Users/kogaryu/ui/scripts/check_html_static_golden_diff.py

printf '\nPASS: UI static loop verified\n'
