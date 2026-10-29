# Frostpunk source-speaker census

Canonical game repository: /Users/antonkrutov/Desktop/frostpunk.
Source: GOG macOS x86_64 content 1.6.1, stored English LANG table, including DLC.
Goal: settle the applicable speaker/roster prerequisite before translating the fixed
316-entry English glossary into 19 remaining locales. This assignment is read-only
semantic source discovery, not translation or permission to rewrite the source.

The owner authorized fresh GPT-6.1 Sol/high contexts, no inherited history, at most
three concurrent reviewers, at most eight prepared packets per assignment. NEVER
use Astra, spawn descendants, use other translation/model services, launch a game,
publish, edit the source glossary, or stage/commit. Work and reports are English.

Read project AGENTS.md, the mandatory sitefor-mods reference, and focused
vn-glossary-source skill/CHARACTERS/GLOSSARY-REVIEW contracts as applicable. No
end-to-end game-text, font, runtime or deployment manuals are needed for this census.
Read known-characters.json and glossary-rules.md once. The current source glossary is
fixed at raw SHA256 915ca2a35d241cf40b32b11186484f3f958cea58a8f6415239f968954714ba05.

## Complete source reads

Read every complete value and reconstructed key in the assigned packets, bounded
to one packet per model tool output (at most 4,590 o200k_base tokens before any
formatting you add). Do not combine eight packets into a truncated output. A packet
contains groups with a key prefix. Every row is [ordinal, key suffix, original
complete value, recorded role]. Concatenate prefix and suffix to restore the key;
the stable source ID is english.lang:<ordinal>. Original text/control constructs
are not truncated. Input bytes and ordered restoration are verified in inventory.json.
Mechanical preparation is NOT semantic review. Never claim unseen fields as read.

Identify actual dialogue, quoted speech, letters/journals/recorded voices and
speaker/addressee/possessor distinctions. Separate actual character voices from
ordinary interface instructions, law descriptions and hypothetical examples. A
person mentioned by someone else is not automatically a speaker. Conditional or
legacy variants remain included; held/deprecated markers do not prove unreachable.

For each speaker/attribution case record exact source IDs, roles/names as explicitly
established, anonymous versus stable identity, singular/collective/joint voice,
evidenced pronouns/gender or unestablished status, controlling variants, attribution
ambiguity and whether the existing character glossary/policy represents it. Keep
quotes short and exact, with complete context read. Never infer gender from a name,
portrait, voice sound, occupation, relationship, stereotype or grammatical noun gender.
Do not merge anonymous roles across events into a fixed individual. A likely name
pun/allusion is a candidate, not confirmed authorial intent.

Owner-approved policies: anonymous speakers preserve event-specific explicit
pronouns/kinship/participant count; otherwise neutral wording, with no invented
identity or gender. Henry Wetherby, Frederick Stockton, Eleanor Owens and Francis
Baker specifically use gender/pronouns unestablished + neutral wording; the two
inventors retain joint plural voice. Captain he/him references do not establish
all scenario leaders or narrators as that same individual. Runtime checks were
skipped and remain unverified, unrelated to this read-only census.

## Report and limits

Write only your assigned reviews/<assignment>.json and, if useful, a short companion
note with the same prefix. Canonical files and packets are immutable inputs. Save
actual read IDs and complete fields, packet/source hashes, reviewer/model identity,
concrete source findings/cases (with exact evidence), named mentions separately,
known-versus-new identity mappings, unresolved questions and unread/truncated gaps.
No finding requires a biography. Avoid redundant generic warnings per source row.
An aggregate no-new-speaker conclusion must follow an actual complete packet read.

Distinguish included-packet findings from global completeness. No single assignment
can pass the whole corpus gate. Never convert counts, regex matches or a generated
status into editorial acceptance. Do not invent missing English glossary entries;
propose a concrete source finding for the coordinator to adjudicate with the owner.
Report measured usage at a cutoff if exposed, otherwise unknown; coordinator will
collect actual session telemetry separately. Stop within your eight-packet scope.

## Receipt shape for new assignments

Prefer coverage.actualReadIds as an explicit ordered list of stable IDs,
coverage.completeFields as ["reconstructed key", "original complete value", "recorded role"],
coverage.unreadIds as an explicit list (empty only after actual complete reads),
and packets as objects with number and sha256. Include sourceSha256 and semantic
cases/findings with exact source IDs. Do not copy every raw key/value into the receipt;
immutable source packets already preserve those bytes. The actual read must still
cover every complete field before producing its ID list. Counts alone never prove review.
