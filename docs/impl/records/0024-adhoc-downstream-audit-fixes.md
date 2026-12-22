# Downstream Audit Fixes

## Work contract

Direct request (2026-12-22) from the owner, after an audit of the downstream repositories:

- make the key pattern function work for extension kinds, because book-ocr has its own copy;
- add a recipe type for UUIDv5 archive IDs;
- fix `docs/design/identifiers.md`, which still promises a migration tool.

KN Event Horizon record 0125 reports the same gaps as findings BO3-01, BO3-02 and BO3-04. Changes
to book-ocr and KN Event Horizon, and a release, are out of scope.

## Implementation and decisions

- **Pattern.** `keys.key_pattern` takes the keyword `registry`, which defaults to `CORE`, so
  existing calls keep their result. An unregistered label raises `registry.unknown_kind`. It was a
  bare `KeyError`.
- **Recipe type.** `Value(type="archive", prefix=...)` accepts the prefix and a lowercase,
  RFC-variant UUIDv5, and refuses anything else as `type.union`. It is a separate type because
  widening `opaque`, which means UUIDv7, would change what registered recipes accept.
- **Registry schema.** Released schema bytes are fixed within 3.x, so the type is published in a new
  `kn-ontology.key-registry` `1.1.0` schema and the `1.0.0` file is unchanged. One model reads both.
  A registry declares the lowest version that holds its types, which keeps the digest of `CORE` and
  of every snapshot without the type.
- **Capture.** The compatibility capture listed extension families by schema ID alone, so a second
  version replaced the released one. It now lists the later version under its own name.
- **Specification.** The migration section states that kn-ontology ships no migration tool,
  crosswalk format or historical reader, as record 0022 decided. The migration rules still bind a
  producer that keeps historical records.

## Acceptance evidence

Status: accepted.

- `tests/keys/test_canonical.py::test_archive_identity` checks the type alone and in a union,
  against the independent oracle.
- `tests/keys/test_registry.py` checks the pattern over a merged registry, the version rule at every
  nesting position, and both published schemas.
- With this source tree on its import path, book-ocr's `REGISTRY` keeps the digest it has under
  `v3.0.0` (`3fad7d540511e53da5e533912631588a8e87617163ce9a85843bbefdd0b44745`), and
  `key_pattern(..., registry=REGISTRY)` equals book-ocr's own function for its three kinds.
- `make ci` passes, including the unchanged `v3.0.0` release baseline.

## Handoff

The plan had no open task before or after, and no registry status changes. Downstream work after the
next release: book-ocr can replace its `key_pattern` copy, and KN Event Horizon can declare archive
fetch references with the `archive` type instead of a string in `compact-key-contract`.
