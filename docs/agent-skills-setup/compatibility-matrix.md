# Compatibility is per object, not a green product-pair matrix

The generated matrix is retired. Its presence did not prove a real client loaded
the result. The Skill now discovers the selected source/target and consults only
the relevant conversion guidance.

See [discovery](../../skills/agent-skills-setup/references/discovery.md),
[rules](../../skills/agent-skills-setup/references/instructions.md), and
[MCP](../../skills/agent-skills-setup/references/mcp.md).

To list the helper's built-in profiles from the checkout:

```sh
python3 skills/agent-skills-setup/scripts/migrate_context.py inspect --list-profiles
```

The [product index](../../skills/agent-skills-setup/references/products.md) also
covers clients that need documented, manual discovery. Each product has its own
reference. Use the [validation status](../validation-status.md) to check the
evidence for native discovery and activation.
