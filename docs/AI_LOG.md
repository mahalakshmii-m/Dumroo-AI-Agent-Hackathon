# AI log

Add a row whenever AI helps, while you still remember. Judges ask what it got wrong, so record that too.

| When (IST) | Tool | Used for | What it got wrong | What we changed or rejected |
| --- | --- | --- | --- | --- |
| 27 Dec, 11 PM | Claude | Project plan and repo structure | Planned to give credit for disputed work straight away, which would have rewarded subtle bad work | Credit now waits for a person |
| 27 Dec, 11 PM | Claude | Installed uv, the libraries, Ollama and the model on the Mac; wrote `docs/STEPS.md` | Tried Homebrew first without checking that this account could write to its folder, so that install failed | Used the official uv and Ollama downloads instead; rejected Homebrew's suggested `sudo chown` |
| 27 Dec, 11:30 PM | Claude | Code and tests for the network, agents, attacks and dashboard | Its first replay attack could resend a request before the original arrived, so it might have worked by accident | It now resends a request that is known to have arrived |
| 27 Dec, 11:55 PM | Claude | Ran everything with the real model, read every worksheet and fixed the agents | Its code had only been tested with fixed replies. With the real model, runs hung, six questions became three, and both agents agreed on wrong answers. Its first prompt fix also made Writer ask for "girls in rupees" | Limited reply length, checked the question count, used a new seed for each request and rewrote the prompts. 4 of 42 confirmed questions are still bad, and the report says so |
| 28 Dec, 12:15 AM | Claude | Wrote the main guide, `docs/GUIDE.md` | Its draft said that scores should match on every run. With the real model, the demo's trust scores and even the number of questions can change | Ran every command and listed what must match and what can differ |
| 28 Dec, 1:30 AM | Claude | Checked the code against the brief; built live progress, the new dashboard and `agentnet verify` | The dashboard first listed a job's future steps before the finished ones, and the stop test never ended if the job finished first. It had also said that fixed-reply runs are always identical, but two review lines can swap | Fixed both, and corrected the guide |
| 28 Dec, 2:00 AM | Claude | Made every run save in the project's own `data` folder; built the analytics page and the lifecycle view | Its first "passed first time" figure was too high (91%), because it left out jobs that Writer redid after an attacker. The page also showed `[object HTMLDivElement]` in place of some counts | Corrected the rule, which gives 79% (22 of 28) with the real model, tested the totals against a run counted by hand, and fixed the page |
| | | | | Add what you changed or rejected yourself |
