# Demo script (3 to 4 minutes)

Hide the dashboard link while recording, because it contains the token that controls the run. To prove everything in one go, end with `agentnet verify --llm scripted`, which takes about 6 seconds.

| Time | Show | Say |
| --- | --- | --- |
| 0:00 | `agentnet demo --keep-open`, then the dashboard | Who each agent is, who owns it, what it may do |
| 0:30 | The log on the dashboard | How Planner found its partners, using the logged reasons |
| 1:15 | The finished worksheet | How each answer was checked |
| 1:30 | `agentnet attack impersonation` | What was tried, the response, the score |
| 2:00 | `agentnet attack fake-reviews` | Why new accounts weigh nothing |
| 2:30 | `agentnet attack bad-work` | How the job was rescued |
| 3:00 | `agentnet demo --llm scripted --delay 3`, then press Stop on Writer | What the person can see and stop |
| 3:30 | `agentnet attack bad-work --style subtle` | Be honest about the limits |
