# Frostpunk Thai independent dependency review

Review the corrected Thai text for Frostpunk GOG macOS x86_64 1.6.1 against
the original English. Launch requires separate owner authorization. Use a
fresh context with no inherited history. Verify the actual provider, model
and reasoning from live session evidence before reading the corpus. The only
approved combination is `openai/gpt-6.1-sol` with High reasoning.

Work in `/Users/antonkrutov/Desktop/frostpunk`. Read the localization audit
workflow and verify the pins in
`dist/th-independent-closure-v2-20261117/manifest.json` with SHA-256
`0437f1b4a0b754f6f9487e35620592fb17414418350b094efe3cbef7fcb9969f`.
Resolve the historical checkpoint with the `git show` commit and path in
`checkpointAtPreparation`. The Thai LANG under review has SHA-256
`03bd3a0e3c17ff8d52e5cc18063e0be7c88c63473135aeefa3177ff5906fd121`.

- Review all 13,494 closure IDs, including the 4,176 mandatory regressions.
  The immutable `review-rows.jsonl` contains the original English, the
  pre-correction Thai and the current Thai in canonical closure order.
- `dist/th-independent-review-handoff-20261117/review-slices.json` has
  SHA-256 `04bb417a6b7d964a28dc55d6b8c47c464439ab5415c15a7ba9946af80d6a78bb`.
  It indexes the same rows in 64 bounded slices. To extract a slice, read
  exactly each recorded byte segment from `review-rows.jsonl` and concatenate
  in the recorded order. Verify the slice SHA-256. The indexed prior
  receipts identify scope. Form your own linguistic judgments.
- Read complete scene and UI groups in context. Use the paired English and
  Thai corpora for neighbors and repeats, the approved 328-entry Thai
  glossary, and the source dependencies in `closure-plan.json`. Follow
  serialized cinematic and authored subtitle cue order. Review the four
  native display fields against the role ledger and their LANG dependencies.
- Assess meaning, natural standard Thai, character and place identities,
  terminology, credits, source anomalies, markup, formatters and branch
  bindings. Preserve exact symbol identities and stable duplicate occurrences.
  Record runtime questions separately from text defects. Context read for
  a particular item does not confer credited review of another item.

Return the exact reviewed stable IDs and evidence hashes, mandatory coverage,
and findings keyed to the reviewed target UTF-16 SHA-256. Explain the source
and contextual evidence and identify any bound dependencies. Report model
verification and actual usage when available. Use the receipt and index
shape of the existing first zh-TW cycle at
`dist/zh-TW-independent-review-evidence-20261113/index.json`. The coordinator
uses `tools/verify_th_independent_review.py` to reconcile the new receipts
against the Thai closure and target hashes. Keep source and target inputs
read-only. The coordinator adjudicates findings and authors corrections.
This assignment grants no descendants, runtime launches, publication or
deployment. Subsequent correction review follows the exact pinned delta.
