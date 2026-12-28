# Who typed the labels, and what they had seen before

Written on 27 December 2026, 21:55 IST: after the answers of A and B had been locked, before agreement on all bills was computed, before the third typing, and before anything of V2 was scored or any reading of V2 was opened. This page is the one source for every sentence about our annotators.

## Who
Annotators A, B and C are **members of the hackathon team**. They are not external reviewers. The team assigned their tasks separately, with the instruction not to discuss answers and not to use AI assistance. That they kept to it is what the team states. We cannot check it.

What the setup itself ensures: each had a file that shows the masked picture only, with no draft, no reading of a program and no answer of another annotator. Each file of answers was committed as it came, before anybody compared it.

**Words we use:** "team-member annotators working independently of one another". **Words we do not use:** external, outside or third-party reviewers; "independent reviewers" without saying that they are of the team; "expert"; "gold standard".

## What each had seen before
Each portal asked once, before the first bill: "Have you already seen test results of this project, or read what a program found on these bills?"

| Annotator | Answer in the file | What exactly |
|---|---|---|
| A | no | |
| B | **yes** (the answer in the file stands as it came) | a later statement says the opposite: see below |
| C | **yes** (all of C's files) | not stated further. No result on V2 existed |

**A discrepancy at annotator B, not resolved by us.** B's file, saved on 27 December at 21:53 IST, answers the question with "yes". On the same evening, 23:13 to 23:14 IST, B stated in a private message to the team that no earlier result had been seen, and that the work was done by hand by looking at the pages. The message is kept by the team.
The message reached this record after the labels were final (6874e90) and after the first scoring of V2, and it changed neither. The project lead, who is a different person from annotator B, passed the message on and stated on the same night that B is a member of the team who annotated by hand beside A and C. The lead runs the project's AI session; that B read its reports is not established by anything. Both statements of B stand here side by side. We do not know which one is right, so the text of the report counts B as **possibly exposed**, and the extra computations below stay as registered. The statement comes through the team and was not checked by anybody outside it.

To be recorded for each, as the person says it: results of V1 seen (which, when)? readings of a program on V2 bills seen? took part in checking V1's labels? Nothing is guessed.

What the record shows: Patram's replies on the V2 bills were read on 27 December between 12:13 and 18:12 IST and were committed without having been opened. No result on V2 exists yet. So nobody can have seen a result of V2. Results of V1 could be seen.

## What follows, fixed before the scoring
1. **Labels stay under the frozen rules** (`V2_CONFIRMATION_PROTOCOL.md`, section 3; `V2_ADJUDICATION.md`). A label counts where A and B typed the same. No label comes from B alone.
2. **Prior exposure is reported in the main text**, beside the agreement, not in a footnote.
3. **One more computation, described only:** V2 is scored once more with the labels of A alone, who said that no result had been seen. It stands beside the frozen result, also if it is worse.
4. If it turns out that B had seen a program's reading of a V2 bill, B's answer on that bill is not independent of the systems under test. The report then also gives the agreement without these bills, and their number.
5. If A and B decide open points together, the report says "decided together by the two annotators, one of whom had seen earlier results".

## A deviation from the frozen rule, recorded before the scoring
27 December 2026, 22:58 IST. Rule 4 of `V2_ADJUDICATION.md` asks for a third person who "has seen no result". C's file says that results had been seen. The rule's fallback, a decision by A and B together, would not mend this: B had seen results too, and both knew their own answers. We keep C's decisions, made from a masked page without any answer or name, and say so wherever the labels are described. What C had seen can only be from V1 or from invented pages: no result on V2 exists.

To show how much hangs on it, V2 is scored once more in each of these ways, described only (`scripts/v3/v2_other_labels.py`):
- with the labels of A alone, who had seen nothing;
- on the bills on which A and B agreed without any third typing. No decision of C is in these labels.

## When V2 is scored
113 bills are eligible at this moment, 121 at most with the 8 bills that only C's own typing of the random sample can decide. That typing is said to exist and has not reached us. V2 is scored when it arrives, or on 28 December at 06:00 IST without it, by the rule for partial answers (`V2_AUDIT_PROTOCOL.md`). The time is fixed now, so it cannot depend on a result.

## Final labels, before the scoring
27 December 2026, 23:13 IST. C's typing of the random sample arrived (77473d4), so no bill is undecided and V2 is scored now, as fixed above.

| | Bills |
|---|---|
| V2 pages after the privacy check | 127 |
| no bill with products | 1 |
| the same lines as an earlier bill | 6 |
| **eligible** | **120**, with 265 lines, 255 of them with a batch number that was read, 254 of these usable as one. One of the 120 repeats another and was not caught by the rule (V2_AUDIT_RESULT (kept in the private repository)) |
| of these, A and B typed the same | 81 |
| of these, C's typing decided | 39 |

C's export says that not every step of the portal was finished. The 30 bills, the 33 bills with open points and the 40 timed bills are complete. What is open can only be a step of practice, which counts for nothing.

Three people on the same 30 bills (`results/rigour/v2_audit.json`): where A and B typed the same, C typed the same on 19 of 22 bills (86 of 100, 95% interval 65 to 97). So some labels on which two agree are probably wrong. They are not changed; V2 is also scored with C's reading on these bills.

## The timing test
Its persons are the same team members. They know the project, they are not chemists, and the bills are invented. It says how long these persons took, not how long a pharmacy takes.

## V1
V1's labels began as drafts by an AI and were checked by two persons of the team (`docs/TEST_PLAN.md`, `docs/ERRATA.md`). Whether one of them also typed V2 is recorded above as soon as the team has said so.
