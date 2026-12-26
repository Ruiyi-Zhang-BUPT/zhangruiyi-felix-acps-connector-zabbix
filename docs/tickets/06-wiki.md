# 06: Two-space technical and user wiki

**Status:** done

**What to build:** bundled tech and user wiki, heading-aware index, search and read capabilities, path safety.

**Blocked by:** 01

## Acceptance criteria

- [x] at least 10 wiki pages split across user and tech, each with title and heading structure.
- [x] search can filter by space and ranks title/heading hits above body hits.
- [x] read rejects traversal/non-markdown; returns page metadata, content and truncation flag.
- [x] tests cover empty search, missing page, truncation, both spaces.
