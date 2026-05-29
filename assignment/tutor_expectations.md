# Tutor Expectations

This document captures what I expect to see in student submissions, aligned with the
requirements engineering lecture materials.

## References (lecture materials)
- Week 1 — URS overview: `lecture_materials/Week1_URS.md`
- Week 1 — URS example structure and phrasing: `lecture_materials/Week1_URS_Example.md`
- Week 1 — URS verification checklist + traceability: `lecture_materials/Week1_URS_Verification.md`
- Week 2 — SRS overview ("shall" language, testability, common mistakes): `lecture_materials/Week2_SRS.md`
- Week 2 — SRS worked example (FRs, tests, traceability): `lecture_materials/Week2_SRS_Example.md`
- Week 2 — SRS verification checklist (separation, edge cases, traceability): `lecture_materials/Week2_SRS_Verification.md`

## Functional Requirements
Students must clearly distinguish **functional requirements (FRs)** from
**non-functional requirements (NFRs)** (see `lecture_materials/Week2_SRS.md`, and the
verification checklist in `lecture_materials/Week2_SRS_Verification.md`).

A common mistake is treating performance (e.g., response time), security (e.g., encryption,
TLS, encrypted channels, HTTPS, secure data transmission), and concurrency as **functional**
requirements. These are quality attributes and belong in NFRs, not FRs
(see `lecture_materials/Week1_URS.md` and `lecture_materials/Week2_SRS.md`).

Any requirement whose primary concern is *how securely* or *how fast* data is transmitted
(e.g., "ensure data transmissions occur over an encrypted channel", "use TLS", "respond within
5 seconds") is a non-functional requirement, even if it is phrased with "shall" language.

Each FR should:
- use clear mandatory language ("**The system shall...**") (see `lecture_materials/Week2_SRS.md`)
- describe a discrete, **observable and testable** behaviour (not implementation detail)
  (see "focus on the *what*, not the *how*" in `lecture_materials/Week1_URS.md`)
- avoid vague terms ("fast", "user-friendly") unless made measurable (see
  `lecture_materials/Week2_SRS_Verification.md`)

Students should also include **error and edge cases** as FRs when the system must exhibit a
distinct behaviour (see the "missing edge cases" prompts in
`lecture_materials/Week2_SRS_Verification.md`). For example: invalid repository name,
authentication failure, API rate limiting, empty repositories, and API/network failures.

## System Test Cases
System test cases must be specific enough that a tester could determine pass/fail without
interpretation (see the emphasis on verifiability in `lecture_materials/Week2_SRS.md`).

Vague expectations like "the system works correctly" or "handles the error" are not
acceptable. I want concrete expected outputs, e.g.:
- the exact error message displayed
- the structure/content of any JSON file generated
- the precise condition that constitutes success/failure

For examples of the level of specificity I’m looking for, see the "System Tests" section in
`lecture_materials/Week2_SRS_Example.md`.

Every FR must have at least one corresponding test case (see traceability expectations in
`lecture_materials/Week2_SRS_Verification.md`). I also expect **negative tests** (invalid
credentials, invalid repository names, API failures, empty repositories). Submissions that
only cover happy paths have not demonstrated robust thinking about system behaviour.

## Traceability Matrix
The traceability matrix must map:
- each **user requirement** (URS) to one or more **system requirements** (SRS/FR or NFR)
- and to at least one **verification artifact** (e.g., a system test)

This aligns with the traceability emphasis in `lecture_materials/Week1_URS_Verification.md`
and `lecture_materials/Week2_SRS_Verification.md`. For a worked example of URS → FR → Test
linking, see `lecture_materials/Week2_SRS_Example.md`.

If a user requirement is addressed by an NFR rather than an FR, students should say so
explicitly rather than skipping it or leaving a blank.

Identifiers used in the matrix must match identifiers used elsewhere in the document
exactly — mixed naming conventions (e.g., "FR-02" in Section 3 but "FR2" in the matrix)
suggest the student did not verify their own work.

## Rubric structure note (for the grading system)

The rubric total is **6 points**: 2 (FR) + 3 (TC) + 1 (TM). These are the only three
positively-scored sections. "Overall coherence and alignment" is NOT a separate
mark-bearing section — it is a global deduction of up to 1 point applied to the total.
It has no positive marks of its own. Do not allocate it as a section with max_marks > 0.

A deduction under "Overall coherence and alignment" must not re-penalise the same
underlying mistake already deducted within FR, TC, or TM. For example, if NFR
misclassification already caused a deduction in FR, it must not also appear as a coherence
deduction. Each root mistake must be counted exactly once, in the most relevant section.

## Taxonomy deduplication notes (for the grading system)

The following taxonomy entries address the same single rubric penalty band and must **not** both
be applied in the same submission — apply only the one that better describes the dominant problem:

- `tc_lacks_concrete_expectations` and `tc_non_testable_scenarios` both address the rubric's
  "Non-testable scenarios" band. They diagnose the same root failure (test cases that cannot be
  objectively verified) from slightly different angles. Choose the more applicable one and discard
  the other.

The following taxonomy entries create a cascading dependency that must **not** produce two
separate deductions for the same requirement:

- If a requirement is already penalised under `nfr_misclassified_as_fr`, do not also list it as
  evidence under `fr_lacks_technical_precision`. A misclassified requirement's word choice is
  irrelevant once the structural error is identified — examine language precision only for
  requirements that are correctly classified as functional requirements.
