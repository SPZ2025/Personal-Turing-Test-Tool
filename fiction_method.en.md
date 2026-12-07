# Fiction tasks from source passages

[中文方法](fiction_method.md) · [Quick start](README.en.md)

A writer receives a task and reconstructs one scene. The task names the characters as the passage names them, uses the original forms of address for unnamed figures, and establishes their relationships and surroundings. It specifies who initiates an action, who can observe it, and at what point the reader learns its meaning. Dialogue, rhythm and minor descriptive choices remain open.

## Task fields

| Field | Question it answers |
|---|---|
| `scene_premise` | Who is present at the opening? Where are they, how are they related, and what has already happened? Include period details only when supported by the passage. |
| `dramatic_pressure` | Which desires, expectations or observations give this scene tension? A group scene can show social order through small departures from it. |
| `narrative_progression` | Which two or three changes depend on each other, who acts or responds, and in what order do revelations occur? |
| `perspective` | Whose perceptions can the narration enter? What is known, what is inferred, and what remains uncertain? |
| `writing_constraints` | What approximate length and scene boundaries apply? The language may also be specified, for instance “Write about 800 characters in vernacular Chinese” or “Write about 500 characters in Classical Chinese.” |

Leave language choices open throughout the five fields. “Hearing footsteps, she lowers her voice and urges her companion to hurry” records an action in the scene. Omit directions such as “write in a restrained tone,” “favor short sentences,” or “imitate the author,” and even comments such as “any style is fine.” If the task omits a language, the blind writer uses the language of the task.

For example, if one diner answers a question addressed to another, preserve the speaker, the person asked and the witness. The writer may open on the witness lowering a fork or on the addressee pausing. The relational fact survives either choice. [JSON schema](schemas/apt_fiction_task_v1.schema.json)

## From passage to blind draft

1. A fresh analyst reads the source, decides eligibility and describes the scene and the timing of disclosures in fresh language. A description, conversation or change in understanding can qualify without a dramatic climax.
2. A separate constructor sees only the scene map and length estimate. On revision it also receives the previous task and audit feedback.
3. A separate auditor compares the task and passage. Executability, correspondence to the scene, creative latitude and textual boundaries, and fidelity to the viewpoint must each reach 4/5. Any mention of prose style scores below 4 on criterion 3. The engine also returns common explicit style directions for revision. Reject copied dialogue, unsupported biography, later spoilers or a material swap in who acts or knows something. The engine allows two revisions.
4. The optional writer sees the approved task alone. These scores apply to the task; evaluating whether the draft actually preserves each character's actions is a separate comparison.

The job prompts are saved at initialization. Run each edition in a new directory when comparing instructions on the same passage.

## Design references

Reverse instruction generation follows LongForm. Character roles and motives draw on STORIUM; the scene plan and its progression draw on Re³. Focalization informs the distinction between narrator, observer and the information accessible to the reader. The five fields, thresholds and revision limit are project design choices. [LongForm](https://aclanthology.org/2024.findings-emnlp.414/) · [STORIUM](https://aclanthology.org/2020.emnlp-main.525/) · [Re³](https://aclanthology.org/2022.emnlp-main.296/) · [Focalization](https://www-archiv.fdm.uni-hamburg.de/lhn/node/18/revisions/18/view.html)
