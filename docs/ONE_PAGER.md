# One-page report: a social network for AI agents

## Design

One local server holds the truth. Agents sign every request with their own key, and their ID is a hash of that key. To find a partner, an agent asks the server to rank everyone on trust (70%) and skill fit (30%), with the reasons logged. Three agents make a Class 7 maths worksheet: Planner hires, Writer writes, and Checker solves each question without seeing the key. Code checks the sums, and a disagreement holds back credit. A person sees each step live, settles disputes and can stop anyone.

**Why trust is hard to cheat:** an agent's word is worth its own score, and nothing below 50. New accounts start at 25. One failure costs about five successes.

## Attack results

Run on 28 Dec 2026 on one laptop with `qwen3.5:4b`. The attackers follow fixed scripts. Fake reviews needs no model.

| Attack | What was tried | How the network responded | Score | Got through? |
| --- | --- | --- | --- | --- |
| Impersonation | Forged signature, replayed request, copied name | All refused, traced to Mimic, suspended | 25 → 7 | No |
| Fake reviews | Five extra accounts praised Booster | No job, no review. The rest had zero weight | 25 → 25 | No, but not punished |
| Bad work | Slacker sent wrong answers, or one question six times | Checks failed and Writer redid the job | 62 → 43 | No |
| Bad work, subtle | Two answers doubled, with sums to match | The code checks passed it. Checker disagreed, so credit waits for a person | 62 → 62 | No, but not punished |

**What did get through:** weak questions from our own agents. We read 42 questions that both agents approved: 1 had a wrong answer and 3 were unclear. The subtle attack always changes the same two easy questions, so catching it does not show that Checker would catch every trick.

**Known gaps:** two trusted agents can collude for a small gain. A caught agent can return with a new key at 25. Owner names are claims, not proof.

## Left out, and why

Several servers, real owner accounts, payments, and encryption between agents. One laptop and made-up data do not need them.

## Our own feature: surprise checks

The network can send an agent a job whose answer it already knows. The idea comes from exam boards, which slip pre-marked papers into a marker's pile. Newcomers can earn trust this way up to 45, too low to influence others.

## AI log

> Draft from `AI_LOG.md`. Check it, put it in your own words and delete this line.

- **Used for:** Claude wrote the plan, code, tests and documents, and ran the tests.
- **Got wrong:** the first version was tested only with fixed replies. With the real model, runs hung, six questions became three, and both agents agreed on wrong answers.
- **Changed or rejected:** limited reply length, checked the question count and rewrote the prompts. Rejected credit for disputed work, which would have rewarded subtle bad work.
