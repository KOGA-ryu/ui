SHELL := /bin/bash

.PHONY: verify-ui-static generate-html-static validate-ui-grammar validate-ui-adapters validate-html-static validate-html-static-generated check-html-static-golden

verify-ui-static:
	/Users/kogaryu/ui/scripts/verify_ui_static_loop.sh

generate-html-static:
	/Users/kogaryu/ui/scripts/generate_html_static_renderer.py

validate-ui-grammar:
	/Users/kogaryu/ui/scripts/validate_ui_grammar_dictionary.py

validate-ui-adapters:
	/Users/kogaryu/ui/scripts/validate_ui_adapter_mapping.py

validate-html-static:
	/Users/kogaryu/ui/scripts/validate_html_static_renderer.py

validate-html-static-generated:
	/Users/kogaryu/ui/scripts/validate_html_static_generated_renderer.py

check-html-static-golden:
	/Users/kogaryu/ui/scripts/check_html_static_golden_diff.py
