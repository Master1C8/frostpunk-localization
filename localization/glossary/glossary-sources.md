# Frostpunk English glossary evidence

Game: Frostpunk, GOG macOS x86_64, content 1.6.1; source locale `en`.
All `localization/` paths below refer to the canonical game repository at
`/Users/antonkrutov/Desktop/frostpunk`, not the master site checkout.
Owner request: create the English source glossary. Standard localization was
selected earlier. Publication, game-text translation and deployment are separate.
No initial canonical Frostpunk glossary existed when `glossary work frostpunk en`
was run on October 29, 2026.

## Selection scope

The draft draws on the complete stored 23,475-row English LANG export, with
ordered IDs `english.lang:<ordinal>` in `localization/source/english-occurrences.jsonl`.
The game repository preserves those source rows; the master repository owns the
canonical glossary after integration. The source inventory hash and ordered entry
set are pinned in `review/input-snapshot.json`.

Selection is by translation risk and recurring function across the base scenarios,
The Last Autumn, On the Edge and Endless variants, rather than a numerical quota.
The estimated candidate corpus slightly exceeds 200,000 prose words, so this uses
separate coverage groups: leaders and named voices; population and factions;
resources/health/heat; scenario and place names; buildings; laws/abilities;
construction/relations; research; and relic terminology. Ordinary menu commands,
every descriptive map waypoint, technical keys and credits names are not expanded
into glossary entries simply to increase the count.

`evidence-candidates.json` is a reproducible literal-occurrence navigation index.
It is not a semantic dependency graph, a complete roster or an editorial receipt.
Its primary candidates can be event headings; exact definitions must be checked
against the relevant source fields, not accepted from a matching string alone.
The assembler only serializes model-authored TSV fields and indexes original text.
It does not generate definitions or translations.

Whole-game source reachability, code-owned strings, embedded image/video text and
an exhaustive semantic inventory of all speakers remain separate source gates.
Neither the current entry count nor term matches close those gates. The original
source assessment remains a historical snapshot; the owner waived only the runtime
loader/font stage, not source completeness or editorial quality.

## Character and address decisions

- **Captain:** 19880 explicitly says “He must mend his ways”; 19967 uses “him”.
  15080 describes the Captain assuming Protector of the Truth and uses “He”.
  These establish the source pronoun usage, not a universal identity for every
  scenario protagonist.
- **Construction-site Boss:** 3270 quotes a foreman referring to the player's
  boss as “he”. Do not merge an appointed Foreman with the player role.
- **Euphemia / Effie MacLachlan:** 22046 names the journal narrator Euphemia;
  3667 identifies Effie and explicitly uses herself/she/her. The community
  [Effie MacLachlan entry](https://frostpunk.fandom.com/wiki/Effie_MacLachlan)
  supports the name connection. No extra biography from that page is required
  for the compact meaning.
- **Lord Craven:** 9656, 9660 and 9677 explicitly use he/him. The draft removed
  an unsupported alias merge with **Ebenezer Craven**, who is named as Prime
  Minister in 4498/4502/4506. Those telegrams alone do not establish identity.
- **Nikola Tesla:** 16421 supplies the full name; 5997/6002 use him/his.
  6030 contains the audio-diary voice. Historical biography is not substituted
  for the game's alternate-history account.
- **Nansen:** 6094 and 7128 explicitly use him/his; 6106 records the expedition
  note. His role is separate from the collective voices of the scientists.
- **Winston Sheffield:** 4902 explicitly describes “a man” and quotes his notebook.
- **Sir Thomas Watters:** 18744 links the surgeon to his notebook (18746).
- **Erasmus Quain:** 18753 uses his and links the diarist to 18755.
- **Lieutenant R. Phillips:** 18756 uses his and links the journal (18758) to
  HM Resolution. Do not invent an expanded first name.
- **Henry Collins:** 18762 uses his and links the letter to 18764. Its addressee
  remains his wife; this does not justify inventing her name or speech.
- **Frederick Stanhope Morton:** 18768 uses he and describes the young engineer.
  His journal's first-Generator belief is explicitly qualified in that same row.
- **Royal Society diarist:** 18741 explicitly uses she/her; 18743 is the account
  of the Bunkhouse design. Keep this narrator unnamed.
- **Robert:** 18782 explicitly uses he/his for the child and records his quotation.
  The child's personification of the toy horse is a separate referent.
- **Henry Wetherby:** the signed note is 18779. **Frederick Stockton:** the
  signed resignation is 18788. **Eleanor Owens / Francis Baker:** 18750 attributes
  the joint prosthesis notes, and 18752 uses a plural author voice.
  No individual gender/pronouns are established in these checked passages.
  On October 29, 2026 the owner explicitly approved neutral wording for these
  four names while preserving identity and the two inventors' plural voice.
- **Anonymous speakers:** on October 29 the owner approved event-specific
  pronouns/kinship where stated, otherwise neutral wording without inventing a
  shared identity. For example, 7416 and 7430 swap the victim/assailant pronouns;
  one generic fixed male speaker would lose that distinction. This policy also
  covers unestablished anonymous letter/report authors and introductory voices.

Internal menu keys Claire/Colin/Desmond/Samson (22064–22071) are not sufficient
proof of the characters' displayed names or speaking identities. In particular,
Desmond2 contains “Mother to Claire”; key spelling must not override that text.
Likewise, **Aunt Sally** is a stick-throwing game described in 3390, not a woman.

Four additional relic voices are represented separately after exact-source review:
Automaton notebook author (18738/18740, he/him); Chemical Plant note writers
(18771/18773, at least two writers with an added instruction in another hand);
Crown Jewels note author (18774/18776, only presumed office, James as addressee);
and Newspaper letter writer (18783/18785, separate from the engineer husband).
The owner-approved anonymous policy resolves unestablished pronouns without
turning authorship assumptions or kinship into gender evidence.

## High-risk terminology checks

- Coal Thumper 137 produces a pile; Coal Mine 133 extracts Coal. Gathering Post
  192 gathers piles. These names must not collapse into one mining concept.
- Prostheses 1145/1146 are items; Prosthetics 15012/15013 is a law. Sustain Life
  14753 and Radical Treatment 14773 define different approaches to grave illness.
- House of Healing 214 does not require Engineers; Medical Post 243 is basic
  care and Infirmary 22 treats grave illness safely. Care House 54 provides care,
  with the applicable Sustain Life condition explained in 19171.
- Support Frame 15573, Steam Boiler 15579 and Thermal Hull 15581 describe Generator
  components. Riser System 828/829 is a separately displayed upgrade label, even
  though its internal key references Thermal Hull. Internal identifiers do not
  override the displayed term or prove that labels are interchangeable.
- **Crève-neige:** 16260 calls it a locomotive. The initial draft's icebreaker
  description was corrected before the frozen review snapshot.
- Favour 22581 is a settlement-panel label; 22179 describes the settlement help
  system. Loyal conditions occur at 7523/7530/7538 and analogous rows. Generic
  personal favours and Pledge of Loyalty are separate senses.
- Saffron Cloud 18767 is an unconfirmed alleged weapon. Its existence or use must
  not become established causation. Relic first-person accounts also remain
  attributed opinions where the source qualifies them.
- Temperature categories are the ordered set Comfortable, Liveable, Chilly, Cold,
  Very Cold, Freezing (Environment rows 349–365), with increasing illness risk.
- Endurance is both a play-mode name and part of Dreadnought "Endurance" (2071).
  Righteous and Resolute are other named Dreadnoughts (2073/2074). Hephaestus and
  Prometheus are named together in the American landing inscription (5870).

## External research boundary

A bounded search for an official public Frostpunk translator glossary/terminology
kit did not locate one. This is not proof that no internal kit exists. The
[developer's The Last Autumn page](https://11bitstudios.com/games/frostpunk_tla/)
was checked as supporting material; the installed game's own text remains the
primary semantic evidence. Frostpunk 2, the board game, the RPG and Beyond the Ice
are not used as sources for this glossary.

## Review and delivery

The immutable review snapshot, bounded assignments and their eventual findings
live in `review/`. Final acceptance must distinguish included-entry fidelity and
English editing from exhaustive source/roster selection. Scripts validate identity,
structure, hashes and counts; they do not certify editorial quality. The current
project checkpoint owns the stage status and any remaining gates.
