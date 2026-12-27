// Asks the server for the state once a second and redraws the parts that changed.
// Small helpers and the lifecycle are in shared.js.

const REFRESH_MS = 1000;
const byId = (id) => document.getElementById(id);
let token = new URLSearchParams(location.hash.slice(1)).get("token") || sessionStorage.token || "";
let state = null;
let connected = false;
const drawn = {};

// Helpers

const nameOf = (id) => state.agents.find((agent) => agent.agent_id === id)?.name || id;

/** A button that asks the server to do something. The key lets it keep the focus on a redraw. */
function button(label, path, content, className = "") {
  const element = make("button", { textContent: label, className, onclick: () => act(path, content) });
  element.dataset.key = `${label} ${path} ${content.agent_id || ""}`;
  return element;
}

/** A part that opens and closes, and stays as it was on a redraw. */
function fold(key, title, ...children) {
  const element = make("details", {}, make("summary", { textContent: title }), ...children);
  element.dataset.key = key;
  return element;
}

/** Redraw one part, only if its data changed, so that buttons do not move while being pressed. */
function draw(id, data, build) {
  const text = JSON.stringify(data);
  if (drawn[id] === text) return;
  drawn[id] = text;
  const part = byId(id);
  const open = new Set([...part.querySelectorAll("details[open]")].map((one) => one.dataset.key));
  const active = part.contains(document.activeElement) ? document.activeElement : null;
  const focused = active?.dataset.key || active?.parentElement.dataset.key;
  part.replaceChildren(...build());
  for (const one of part.querySelectorAll("details")) one.open = open.has(one.dataset.key);
  const again = focused && [...part.querySelectorAll("[data-key]")].find((one) => one.dataset.key === focused);
  if (again) (again.querySelector("summary") || again).focus();
}

// Talking to the server

async function call(path, content) {
  const options = { headers: { "X-Operator-Token": token } };
  if (content) {
    options.method = "POST";
    options.headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(content);
  }
  const response = await fetch(path, options);
  const reply = await response.json();
  if (!response.ok) throw Object.assign(new Error(reply.refused || "The request failed"), { status: response.status });
  return reply;
}

async function act(path, content) {
  try {
    await call(path, content);
    showMessage("");
    await refresh();
  } catch (error) {
    showMessage(error.message);
  }
}

function showMessage(text) {
  byId("message").textContent = text;
  byId("message").hidden = !text;
}

async function refresh() {
  try {
    state = await call("/state");
    connected = true;
    sessionStorage.token = token;
    byId("sign-in").hidden = true;
    byId("content").hidden = false;
    show();
  } catch (error) {
    connected = false;
    byId("network-button").hidden = true;
    if (error.status === 401) {
      byId("sign-in").hidden = false;
      byId("content").hidden = true;
      byId("status").textContent = "Enter the operator token to continue.";
    } else if (error.status || error instanceof TypeError) {
      byId("status").textContent = "The network is not answering. It may have finished."
        + (state ? " This is the last thing it showed." : "");
    } else {
      throw error;
    }
  }
}

// 1. Header

function showHeader() {
  const run = state.run;
  byId("run-name").textContent = run ? `Run: ${run.name} · AI model: ${run.model}` : "Started without a run";
  const [text, colour] = state.stopped ? ["■ Stopped by a person", "bad"]
    : !run ? ["▶ Running", "busy"]
    : { running: ["▶ Running", "busy"], finished: ["✓ Finished", "good"], "stopped early": ["■ Stopped early", "bad"] }[run.status];
  const broken = state.broken_log_entry ? `. Warning: log entry ${state.broken_log_entry} was changed!` : "";
  if (byId("status").textContent !== text + broken) byId("status").textContent = text + broken;
  byId("status").className = broken ? "bad" : colour;

  const networkButton = byId("network-button");
  networkButton.hidden = false;
  networkButton.className = state.stopped ? "" : "stop";
  networkButton.textContent = state.stopped ? "Resume network" : "Stop everything";
  networkButton.onclick = () => state.stopped
    ? act("/control/resume", {})
    : act("/control/stop", { reason: "stopped from the dashboard" });
}

function showElapsed() {
  if (!state?.run || (!connected && !state.run.finished_at)) return;
  const end = state.run.finished_at ? new Date(state.run.finished_at) : new Date();
  byId("elapsed").textContent = `Time: ${duration(end - new Date(state.run.started_at))}`;
}

// 2. Result

function buildResult() {
  const { report, worksheet, note, status } = state.run || {};
  const parts = [];
  if (report) parts.push(...buildReport(report));
  if (note) parts.push(...note.split("\n").map((line) => make("p", { textContent: line })));
  if (worksheet) {
    const sheet = buildWorksheet(worksheet);
    parts.push(...(report ? [fold("worksheet", "The worksheet that was still made", ...sheet)] : sheet));
  }
  if (status === "running" && !report) {
    const busy = state.agents.filter((agent) => agent.activity);
    parts.unshift(make("p", { textContent: "No result yet. Happening now:" }), make("ul", {},
      busy.length ? busy.map((agent) => make("li", { textContent: `${agent.name}: ${agent.activity}` }))
        : make("li", { textContent: "No job is open. An agent may be planning or reviewing." })));
  }
  return parts.length ? parts : [make("p", { textContent: "There is no result to show." })];
}

function buildReport(report) {
  return [
    make("h3", {}, `Attack: ${report.attack} by ${report.bad_agent}`),
    report.got_through ? badge("✗ It got through", "bad") : badge("✓ It did not get through", "good"),
    make("p", {}, `${report.bad_agent}'s score: `, make("strong", { textContent: `${report.score_before} → ${report.score_after}` })),
    make("ol", {}, report.tried.map((tried, number) => make("li", {},
      make("div", { textContent: `Tried: ${tried}` }),
      make("div", { textContent: `Response: ${report.responses[number]}` })))),
    make("p", { textContent: report.explanation }),
  ];
}

function buildWorksheet(sheet) {
  const parts = [
    make("h3", { textContent: sheet.title }),
    make("ol", {}, sheet.questions.map((question) => make("li", {},
      `[${question.difficulty}] ${question.text} `,
      make("strong", { textContent: `Answer: ${question.answer}` }),
      make("span", { className: "quiet", textContent: ` (${question.expression})` })))),
  ];
  if (sheet.needs_person.length) {
    parts.push(badge("! Left out until a person decides, because the two agents disagree", "warn"),
      make("ul", {}, sheet.needs_person.map((question) =>
        make("li", { textContent: `${question.text} (key says ${question.answer})` }))));
  }
  return parts;
}

// 3. Agents

function agentState(agent) {
  if (agent.status === "stopped") return badge("■ Stopped by a person", "bad");
  if (agent.status === "suspended") return badge("! Suspended by the network", "bad");
  if (state.stopped) return badge("■ Network stopped", "bad");
  if (!agent.activity) return badge("● Idle", "good");
  const waiting = agent.activity.startsWith("waiting");
  return badge(waiting ? `… ${agent.activity.replace("w", "W")}` : `▶ Working: ${agent.activity}`, "busy");
}

function buildAgent(agent) {
  const id = agent.agent_id;
  const skills = Object.entries(agent.skills).map(([kind, topics]) => `${kind} (${topics.join(", ")})`);
  const allowed = words(agent.permissions.toSorted().join(", ")) || "nothing";
  const buttons = [agent.status === "active"
    ? button("Stop", "/control/stop", { agent_id: id, reason: "stopped from the dashboard" }, "stop")
    : button("Resume", "/control/resume", { agent_id: id })];
  buttons[0].ariaLabel = `${buttons[0].textContent} ${agent.name}`;
  if (agent.status === "active" && agent.skills["solve-questions"]) {
    buttons.push(button("Surprise check", "/control/probe", { agent_id: id }));
  }
  const changes = agent.score_changes.map((change) => make("li", {},
    make("strong", { textContent: change.before === null ? `Starts at ${change.after}` : `${change.before} → ${change.after}` }),
    ` ${words(change.action)}: ${change.reason}`));
  return make("article", { className: "card" },
    make("div", { className: "top" }, make("strong", { textContent: agent.name }),
      make("span", { className: "score" }, `${agent.score}`, make("small", { textContent: " / 100 trust" }))),
    agentState(agent),
    make("div", { textContent: `Owner: ${agent.owner}` }),
    make("div", { textContent: `Can do: ${skills.join("; ") || "posts jobs only"}` }),
    make("div", { textContent: `Allowed to: ${allowed}` }),
    quiet(id),
    fold(`score ${id}`, `Why the score is ${agent.score}`, make("ol", {}, changes)),
    make("div", { className: "buttons" }, buttons));
}

// 4. Jobs

/** Turn a job's log entries into steps: [label, time or null, colour]. */
function jobSteps(job, entries) {
  const at = (...actions) => entries.find((entry) => actions.includes(entry.action))?.time ?? null;
  const reviews = entries.filter((entry) => entry.action === "reviewed");
  const steps = [
    ["Posted", at("job_posted", "probe_sent"), "good"],
    [job.is_probe ? "Sent to one agent" : "Partner chosen", at("partner_chosen", "probe_sent"), "good"],
    ["Accepted", at("job_accepted"), "good"],
  ];
  const checked = entries.find((entry) => ["work_checked", "probe_checked"].includes(entry.action));
  if (job.status === "cancelled") return [...steps.filter((step) => step[1]), ["Cancelled", at("job_cancelled"), "bad"]];
  steps.push(!checked ? ["Checked", null] : checked.details.passed
    ? ["Passed the checks", checked.time, "good"] : ["Failed the checks", checked.time, "bad"]);
  if (at("work_disputed")) steps.push(["Disputed", at("work_disputed"), "warn"]);
  if (at("dispute_settled")) steps.push([`A person decided: ${job.status}`, at("dispute_settled"), job.status === "passed" ? "good" : "bad"]);
  if (!job.is_probe) steps.push([reviews.length ? `Reviewed by ${reviews.map((one) => nameOf(one.actor_id)).join(" and ")}` : "Reviewed", reviews.at(-1)?.time ?? null, "good"]);
  // In the order they happened, with the steps still to come at the end.
  const when = (step) => step[1] ? Date.parse(step[1]) : Infinity;
  return steps.sort((a, b) => when(a) === when(b) ? 0 : when(a) - when(b));
}

function buildJob(job) {
  const entries = state.log.filter((entry) => entry.details.job_id === job.job_id);
  const symbol = { good: "✓", bad: "✗", warn: "!" };
  let previous = null;
  const steps = jobSteps(job, entries).map(([label, time, colour]) => {
    if (!time) return make("li", { className: "todo", textContent: `○ ${label}` });
    const taken = previous ? ` +${duration(new Date(time) - previous)}` : "";
    previous = new Date(time);
    return make("li", {}, badge(`${symbol[colour]} ${label}`, colour), make("span", { className: "quiet", textContent: taken }));
  });
  const size = job.difficulties.length || job.questions.length;
  const worker = job.worker_id ? nameOf(job.worker_id) : "nobody yet";
  const chosen = entries.find((entry) => entry.action === "partner_chosen");
  const problems = entries.filter((entry) => entry.is_problem || entry.action === "work_disputed");
  return make("article", { className: "card" },
    make("h3", { textContent: `${job.kind === "write-questions" ? "Write" : "Solve"} ${size} question${size === 1 ? "" : "s"}, for ${nameOf(job.requester_id)}, by ${worker}${job.is_probe ? " · surprise check" : ""}` }),
    make("ol", { className: "steps" }, steps),
    problems.length ? make("ul", {}, problems.map((entry) => make("li", {}, badge(`! ${entry.details.passed === false ? "failed" : words(entry.action)}: `, "warn"), entry.reason))) : null,
    chosen ? fold(`ranking ${job.job_id}`, `Why ${nameOf(chosen.details.candidates[0].agent_id) === worker ? worker : `${worker}, and not the top choice`}`,
      make("ol", {}, chosen.details.candidates.map((one) => make("li", {
        textContent: `${one.name}: ${one.eligible ? `rank ${one.rank_score.toFixed(2)}` : "skipped"}, ${one.reason}`,
      })))) : null,
    buildDecision(job));
}

/** What a person needs to settle a dispute, with the buttons to do it. */
function buildDecision(job) {
  if (job.is_probe || !["disputed", "failed"].includes(job.status)) return null;
  const decide = (label, passed) => button(label, `/control/jobs/${job.job_id}/decision`,
    { passed, reason: `a person decided the work is ${passed ? "good" : "bad"}` });
  const buttons = make("div", { className: "buttons" }, decide("Work is good", true));
  if (job.status === "failed") {
    return make("div", {}, make("p", { className: "quiet", textContent: "If the checks were wrong, a person can overturn them." }), buttons);
  }
  buttons.append(decide("Work is bad", false));
  const solving = state.jobs.find((one) => one.source_job_id === job.job_id && one.mismatches.length);
  const questions = !job.result.questions ? null : make("ul", {}, job.result.questions.map((question, number) => {
    const differs = solving?.mismatches.includes(number);
    return make("li", {}, `${question.text} Answer given: ${question.answer}. `,
      differs ? badge(`! ${nameOf(solving.worker_id)} got ${solving.result.answers[number]}`, "warn") : "");
  }));
  return make("div", {}, make("p", { textContent: "Waiting for a person to decide." }), questions, buttons);
}

// 5. The brief

function buildPoint(point) {
  const label = {
    shown: badge("✓ Shown in this run", "good"),
    failed: badge("✗ Failed in this run", "bad"),
    "not shown": badge("○ Not shown in this run", "quiet"),
  }[point.status];
  const [command, then] = point.command.split(", ");
  return make("article", { className: "card" },
    make("h3", { textContent: point.title }), label, make("p", { textContent: point.evidence }),
    point.status === "shown" ? null : make("div", { className: "quiet" }, "To see it: ", make("code", { textContent: `uv run agentnet ${command}` }), then ? `, ${then}` : ""));
}

// 6. Log

function showLog() {
  const select = byId("log-agent");
  const names = ["person", "network", ...state.agents.map((agent) => agent.agent_id)];
  for (const id of names.slice(select.options.length - 1)) select.append(new Option(nameOf(id), id));
  const wanted = select.value;
  const entries = state.log.toReversed().filter((entry) =>
    (!wanted || entry.actor_id === wanted || Object.values(entry.details).includes(wanted))
    && (!byId("log-problems").checked || entry.is_problem));
  byId("log-count").textContent = `${entries.length} of ${state.log.length} entries`;
  draw("log", entries, () => entries.map((entry) => make("tr", {},
    make("td", { textContent: entry.number }),
    make("td", { textContent: new Date(entry.time).toLocaleTimeString() }),
    make("td", { textContent: nameOf(entry.actor_id) }),
    make("td", {}, entry.is_problem ? badge(`! ${words(entry.action)}`, "warn") : words(entry.action)),
    make("td", { textContent: entry.reason }))));
}

// Start

function show() {
  showHeader();
  showElapsed();
  draw("result", [state.run, state.agents.map((agent) => agent.activity)], buildResult);
  draw("agents", [state.stopped, state.agents], () => state.agents.map(buildAgent));
  draw("lifecycle", state.lifecycle, () => buildLifecycle(state.lifecycle));
  draw("jobs", [state.jobs, state.log.filter((entry) => entry.action !== "progress" && entry.details.job_id)],
    () => state.jobs.length ? state.jobs.toReversed().map(buildJob) : [quiet("No jobs yet.")]);
  draw("brief", state.brief, () => state.brief.map(buildPoint));
  showLog();
}

byId("sign-in").onsubmit = (event) => {
  event.preventDefault();
  token = byId("token").value.trim();
  refresh();
};
byId("log-agent").onchange = showLog;
byId("log-problems").onchange = showLog;
history.replaceState(null, "", location.pathname);
setInterval(showElapsed, REFRESH_MS);
(async function loop() {
  await refresh();
  setTimeout(loop, REFRESH_MS);
})();
