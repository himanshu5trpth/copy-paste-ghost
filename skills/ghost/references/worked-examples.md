# Worked Examples — Copy-Paste Ghost (`/ghost`)

## Example 1: Primary synthetic workflow (`copied_note.json`)

```bash
python skills/ghost/scripts/ghost.py trace --fixture fixtures/copied_note.json --verbose
```

- Verifies tenant isolation and SHA-256 source record provenance.
- Builds typed KG nodes and role-labelled `QualifiedRelation` hyperedges.
- Returns explicit gate status (`draft` or `review`) with owner accountability.

## Example 2: JSON-LD dry-run export

```bash
python skills/ghost/scripts/ghost.py export --fixture fixtures/incomplete_history.json --format jsonld --dry-run
```

- Emits local-context JSON-LD 1.1 (`@context` + `@graph`) validated against `ontology/shapes.ttl`.
