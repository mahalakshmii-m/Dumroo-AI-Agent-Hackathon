// Used by both the dashboard and the analytics page.
// Text from agents only ever goes in as text, never as HTML.

function make(tag, options = {}, ...children) {
  const element = Object.assign(document.createElement(tag), options);
  element.append(...children.flat(Infinity).filter((child) => child !== null && child !== ""));
  return element;
}

const quiet = (text) => make("div", { className: "quiet", textContent: text });
const badge = (text, colour) => make("span", { className: `badge ${colour}`, textContent: text });
const words = (name) => name.replaceAll("_", " ");

function duration(milliseconds) {
  const seconds = Math.max(0, milliseconds) / 1000;
  if (seconds < 10) return `${seconds.toFixed(1)} s`;
  return seconds < 60 ? `${Math.round(seconds)} s` : `${Math.floor(seconds / 60)} min ${Math.floor(seconds % 60)} s`;
}

/** Say {Writer: 3, Checker: 1} as "Writer ×3, Checker". */
const listNames = (counts) =>
  Object.entries(counts).map(([name, count]) => (count > 1 ? `${name} ×${count}` : name)).join(", ");

/** One card for each group of agents, with a bar for each stage and who did not reach it. */
function buildLifecycle(groups) {
  return groups.map(({ group, total, stages, ended }) => make("article", { className: "card" },
    make("h3", { textContent: `${group} (${total})` }),
    make("ol", { className: "stages" }, stages.map(({ stage, reached, missing }) => {
      const bar = make("div", { className: "bar" }, make("div"));
      bar.firstChild.style.width = `${(100 * reached) / total}%`;
      return make("li", {},
        make("span", { textContent: stage }), bar,
        make("span", { textContent: `${reached} of ${total}` }),
        Object.entries(missing).map(([reason, names]) => quiet(`Missing: ${listNames(names)} (${reason})`)));
    })),
    Object.keys(ended).length
      ? Object.entries(ended).map(([status, names]) => make("div", {}, badge(`■ Now ${status}: `, "bad"), listNames(names)))
      : quiet("Nobody was stopped or suspended.")));
}
