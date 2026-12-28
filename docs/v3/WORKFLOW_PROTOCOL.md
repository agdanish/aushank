# By hand or with the tool: a small timing test

Preregistration, 27 December 2026, before a person saw one of its bills. Binding with the commit of `WORKFLOW_LOCKS.json`. Until now we said "we have timed neither the tool's user nor a hand search" (`WORKFLOW_AND_IMPACT.md`). This test fills that gap, and only for the people who take part.

## Question
A person holds a purchase bill and the list of failed batches. How long until the person can say which line, if any, is on the list, and how often is the answer wrong: searching every batch by hand, or checking what V3 shows?

## Bills
40 invented bills out of the 220 reserved pages, in an order by SHA-256, with 3 to 12 lines each. Files are made only after the V3 confirmation is scored, so this test cannot touch it. V3's replies are those of the confirmation, as they are, with their mistakes. Nobody chooses bills by how V3 did.
- 20 pairs with nearly the same number of lines and the same task. In 10 pairs each bill has one line on the list. In 4 pairs the list holds a batch that differs from a printed one in one digit, so the right answer is "no line". In 6 pairs nothing was added.
- The list is the real one with 3,005 failed batches, plus the 28 added entries. All bills use the same list.

## Two ways
| By hand | With the tool |
|---|---|
| the picture and a search box that finds any part of a number | the same picture and box, V3's lines with their verdicts, and frames where a person should look |

The hand way is a strong one: the list is complete, in one place and searchable. A PDF for each month, which is what the regulator publishes, would be slower. Of each pair one bill goes each way. Which way comes first changes from pair to pair. A second person has every pair the other way round. No person sees a bill twice.

## Measures
1. **Primary: time per bill**, from the moment the bill appears to the answer. Ratio tool to hand over the pairs, on the log scale, 95% interval from resampling pairs, exact-style sign flips of the pairs.
2. Listed batches that were named, and false alarms. With 10 listed bills each way this is a count, not a test.
3. "I cannot tell", and how often the person left the page.

Each person is reported apart. **Machine time is not in the seconds.** Patram's own time per page stands beside them (`results/speed_*.json`, and the processor in this project).

## Limits, to be written with the result
- One or two members of the team, not chemists. They know the project and may wish the tool well.
- Invented, cleanly printed bills on a screen. In a shop the person also has to find the paper, take the photo and wait.
- It shows how long these people needed on these bills. It shows no time saved in a pharmacy.

## Sentences
Allowed: "One team member needed a median of X seconds a bill by hand and Y with the tool, on 40 invented bills." Not allowed: "saves chemists X hours". If the tool is slower, or more listed batches are missed with it, that is said first.
One scoring run, `results/v3/workflow.json`, never overwritten. Started and not finished: the finished pairs count, and the number is given.
