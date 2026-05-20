# Master UI Template Specs

This directory is the canonical spec layer for the master UI template.

## Files

- `ui-grammar-dictionary.v0.yaml`
  - The vocabulary and composition rules for the template.
  - Defines shell regions, controls, states, actions, nesting rules, and build stages.

## How to use the grammar

1. Treat each `entry` as a contract, not just a component name.
2. Build tokens only after the grammar is stable enough to support them.
3. Build shell primitives before product-specific screens.
4. Validate new components against:
   - parent slot compatibility
   - allowed children
   - supported states
   - supported actions
   - stated constraints

## Current direction

The current draft uses Zed as a structural reference for:

- a compact activity rail
- a persistent sidebar
- tab groups and split editors
- docked utility panels
- a keyboard-first command surface

This is a reference for interaction grammar, not a directive to copy Zed's visual design.
