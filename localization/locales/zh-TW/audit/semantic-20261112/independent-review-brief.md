# Frostpunk zh-TW independent dependency review

Review the corrected Traditional Chinese (Taiwan) text for Frostpunk GOG macOS
x86_64 1.6.1 against the original English. This brief is for the first independent
cycle. The launch requires separate owner authorization, explicit
`openai/gpt-6.1-sol` High reasoning, and no inherited conversation history.

Read the localization audit workflow and the inputs pinned by
`dist/zh-TW-independent-closure-v2-20261113/manifest.json`. Its SHA-256 is
`aebb416dfee192ae9188ba5c39646df49a35c1e71b634bfdd775d1b5927faab2`.
Use the relative paths from `/Users/antonkrutov/Desktop/frostpunk`.
Both manifests pin the historical checkpoint. Read it with
`git show 667aaa880a7629473f3a60d1e1d8f0f76420d4e8:localization/CHECKPOINT.json`
and verify the result against the pinned hash.

- Review all 11,046 IDs in `closure-ids.txt`, including the 4,151 mandatory
  regressions. `review-rows.jsonl` provides the original English, pre-correction
  target and current target in closure order. The reviewed LANG must have SHA-256
  `567b128c93fed03a4935a8fa855100db9337847b55cfce1b525b69efca1b8cfc`.
- Use the paired corpus for neighboring rows, the English glossary and its
  approved 328-entry zh-TW layer for terminology, and the files in
  `closure-plan.json` for scene and consumer evidence. Check cinematic
  fragments in serialized sequence order and subtitle text in cue order.
  Compare duplicate occurrences in context. Check all four native display
  fields against the role ledger and their LANG dependencies.
- Check meaning, Taiwan usage, referents, branch and placeholder binding,
  repeated concepts, preserved credits spans and known source anomalies.
  Distinguish text defects from unresolved source and runtime questions.
  Reading dependencies for context does not expand the credited review set.

Return the closure manifest and target hashes, exact reviewed IDs, the
mandatory-regression coverage, and findings keyed by stable ID. Bind findings
to the reviewed target value hash and explain the source/context evidence and
any affected dependencies. Keep source and target files read-only. The
coordinator adjudicates findings and authors all changes. A later correction
cycle uses only the explicitly pinned exact delta from the coordinator.
