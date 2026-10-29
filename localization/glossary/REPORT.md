# Frostpunk English source glossary — October 29, 2026

This is the historical 316-entry baseline report. The current owner-approved
328-entry local working revision and its source-extension evidence are recorded
in `readiness/2026-10-29/ru-source-proposal/` and the project checkpoint. Its global
integration is pending the nineteen existing locale layers' twelve new IDs each;
the original report and baseline review receipts remain historical evidence.

Created **316 English entries** for standard localization. The master source is
`/Users/antonkrutov/Desktop/SiteForMods/data/games/frostpunk/glossary.json`;
`localization/glossary/glossary.json` is its byte-identical game-project snapshot.
No production glossary, game visibility or application deployment was changed.

## Editorial result

Three owner-authorized fresh GPT-6.1 Sol/high reviewers, without inherited history,
covered 104 original entries each. Each performed two distinct complete editorial
layers, each with source fidelity and a separate natural-English read. Both layers
within a slice belong to the same reviewer; the reviewers are distinct from the author.

Nine initial existing-entry corrections and four source-backed relic-author additions
were reviewed through a 45-ID semantic closure. A further Medical Repatriation correction
received a three-entry source-context recheck in both layers. Each final layer combines
271 unchanged baseline entries and 45 repaired/added entries. All included term/meaning
fields are accounted for, with zero unresolved included-entry findings. See
`review/final-coverage.json` and its immutable baseline/repair receipts.

Corrections cover Faith Keepers' people/building/law uses; Guards' scenario scope;
Care House's Sustain Life condition; non-curing versus treatment; guarded-depot
surveillance; coerced prison reform; natural English; and the distinct law/ability
wording of Medical Repatriation. The draft also corrected Crève-neige to a locomotive
and avoided an unsupported Lord Craven/Ebenezer Craven identity merge.

**Whole-corpus speaker/selection coverage remains needs-review.** Included-entry
editing does not establish exhaustive source or character coverage. Source reachability,
code-owned text and embedded image/video text retain the earlier open gates. The
checkpoint therefore does not mark the full standard-localization glossary stage or
mass-translation readiness as passed. The owner's skipped loader/font stage remains
unverified and is not counted as a runtime pass.

## Scope and decisions

The stored English LANG table is the primary source (content 1.6.1, base game and DLC).
Selection follows recurring translation risks across population, heat/health/resources,
scenarios/places, buildings, laws/abilities, construction, relations, technologies and
relic voices. There is no numerical term quota. Source IDs, gender/pronoun evidence,
owner-approved neutral address policies and disputed identity distinctions are in
`glossary-sources.md`. The player Captain entry remains first; no locale translations exist.

The owner approved event-specific explicit pronouns/kinship, otherwise neutral wording
for anonymous speakers, and neutral wording for Henry Wetherby, Frederick Stockton,
Eleanor Owens and Francis Baker without inventing their gender. Joint authors retain
plural voice; presumed authors and addressees remain distinct.

## Validation and size

`./vnrevival glossary check` passed for the canonical source. All 316 IDs are unique,
the player entry is first, master/snapshot bytes match, and the source corpus is unchanged.
Python syntax and JSON checks passed. These checks validate structure and input identity;
they do not replace the editorial reads. `glossary work frostpunk en` also ran, but its
translation-coverage display does not mean an English translation layer should be created.

- Raw source SHA-256: `915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05`.
- CLI parsed-source fingerprint: `d9711eb4acad4d75fdac1bdfcd32f99a09be0ef04eac945ac1840ecf712fa48a`.
- Compact reference: **9,398 tokens**, up 375 from the comparable
  307-entry draft (9,023); fixed `o200k_base`, `js-tiktoken` 1.0.21.
- Complete working file with shared rules: **9,789 tokens**.
- Raw formatted JSON: 18,488 tokens. Metadata/formatting is separate from
  reference size. The compact/working sizes remain in the 5k–9,999 notice band.

Exact hashes and measurement representations are in `size-final.json`. Counts are local
text measurements, not model request usage, money or speed estimates. Actual reviewer
and mixed coordinator usage, cutoffs, retries/correction turns and unmeasured tails are
recorded separately in `review/usage-final.json`.

Writes to TSV, generated JSON, evidence and repository copies are sequential, not a
multi-file transaction. Final byte parity and hashes were verified before Git delivery.
