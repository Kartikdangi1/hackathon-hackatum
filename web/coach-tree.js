const tierTitles = {
  1: "Clinical foundations",
  2: "Clinical context",
  3: "Deeper discovery",
};

const topicLabels = new Map([
  ["bp_meds", "Blood pressure medication"],
  ["other_meds", "Other medication"],
  ["smoking", "Smoking"],
  ["alcohol", "Alcohol"],
  ["exercise_diet", "Exercise & diet"],
  ["pmh", "Past medical history"],
  ["cholesterol", "Cholesterol"],
  ["family_hx", "Family history"],
]);

// Coach presentation. Fact completion and leaks are snapshots owned by the consultation.
export function createDiscoveryTree(section) {
  const viewport = section.querySelector(".discovery-scroll");
  const tiers = section.querySelector(".discovery-tiers");
  const output = section.querySelector("output");
  const progress = section.querySelector("progress");
  const detail = section.querySelector(".discovery-detail");
  const groups = [];
  let patient;
  let selected;

  function showDetail(fact) {
    selected?.button.setAttribute("aria-pressed", "false");
    selected = fact;
    detail.hidden = !fact;
    if (fact) {
      fact.button.setAttribute("aria-pressed", "true");
      detail.textContent = `${fact.topic} (${fact.id}) — Tier ${fact.tier}, ${fact.status.toLowerCase()}.`;
    } else {
      detail.textContent = "";
    }
  }

  function build(facts) {
    showDetail();
    groups.length = 0;
    tiers.replaceChildren();
    const topicCounts = new Map();
    for (const { topic } of facts) topicCounts.set(topic, (topicCounts.get(topic) || 0) + 1);

    const levels = [...new Set(facts.map(({ tier }) => tier))].sort((a, b) => a - b);
    for (const tier of levels) {
      const band = document.createElement("section");
      band.className = "discovery-tier";
      band.dataset.tier = tier;
      const heading = document.createElement("header");
      heading.className = "discovery-tier-heading";
      const level = document.createElement("span");
      level.className = "discovery-level";
      const number = String(tier).padStart(2, "0");
      level.textContent = `Tier ${number}`;
      const title = document.createElement("h4");
      title.id = `discovery-tier-${tier}`;
      title.textContent = tierTitles[tier] || `Tier ${number} topics`;
      band.setAttribute("aria-labelledby", title.id);
      const count = document.createElement("span");
      count.className = "discovery-tier-count";
      heading.append(level, title, count);
      const requirement = document.createElement("p");
      requirement.className = "discovery-requirement";
      requirement.id = `discovery-requirement-${tier}`;
      const list = document.createElement("ul");
      list.className = "discovery-facts";
      const group = { band, count, requirement, facts: [] };
      groups.push(group);

      for (const { id, topic } of facts.filter((fact) => fact.tier === tier)) {
        const item = document.createElement("li");
        const node = document.createElement("button");
        node.type = "button";
        node.className = "discovery-node";
        node.dataset.fact = id;
        node.setAttribute("aria-pressed", "false");
        node.setAttribute("aria-controls", detail.id);
        const mark = document.createElement("span");
        mark.className = "discovery-mark";
        mark.setAttribute("aria-hidden", "true");
        const label = document.createElement("span");
        label.className = "discovery-label";
        const displayName = topicLabels.get(id) || topic;
        label.textContent = displayName;
        const duplicate = !topicLabels.has(id) && topicCounts.get(topic) > 1;
        if (duplicate) {
          const identifier = document.createElement("small");
          identifier.textContent = id;
          label.append(identifier);
        }
        node.append(mark, label);
        const fact = { id, topic, displayName, tier, button: node, mark, duplicate, complete: false };
        node.onclick = () => showDetail(selected === fact ? undefined : fact);
        node.addEventListener("animationend", () => node.classList.remove("just-discovered"));
        group.facts.push(fact);
        item.append(node);
        list.append(item);
      }
      band.append(heading, requirement, list);
    }
    // Read the stage from its topmost tier down to the encounter.
    tiers.append(...groups.map(({ band }) => band).reverse());
  }

  return {
    reset() {
      showDetail();
      viewport.scrollTop = 0;
    },
    update(patientId, facts = [], discovered, leaks, hideHints) {
      section.hidden = hideHints;
      const rebuild = patientId !== patient;
      if (rebuild) {
        patient = patientId;
        build(facts);
      }
      const count = `${discovered.size} / ${facts.length} discovered`;
      if (output.textContent !== count) output.textContent = count;
      progress.max = facts.length || 1;
      progress.value = discovered.size;

      let unlocked = true;
      let previous;
      for (const group of groups) {
        const { band, count, requirement, facts: topics } = group;
        band.classList.toggle("is-locked", !unlocked);
        requirement.hidden = unlocked;
        if (unlocked) {
          band.removeAttribute("aria-describedby");
        } else {
          band.setAttribute("aria-describedby", requirement.id);
          requirement.textContent = previous.completed < previous.minimum
            ? `Unlocks at ${previous.minimum}/${previous.total} discovered in Tier ${previous.tier}.`
            : `Unlocks when Tier ${previous.tier} opens.`;
        }

        let completed = 0;
        for (const fact of topics) {
          const complete = discovered.has(fact.id);
          const leak = leaks.includes(fact.id);
          const locked = !complete && !unlocked;
          const state = complete ? "Discovered" : locked ? "Locked" : "Available";
          const status = leak ? `${state}, unasked leak recorded` : state;
          if (complete && !fact.complete && !rebuild && !hideHints) {
            fact.button.classList.add("just-discovered");
          }
          if (!complete) fact.button.classList.remove("just-discovered");
          completed += Number(complete);
          fact.complete = complete;
          if (fact.status === status) continue;
          fact.status = status;
          fact.button.disabled = locked;
          fact.button.classList.toggle("is-complete", complete);
          fact.button.classList.toggle("is-locked", locked);
          fact.button.classList.toggle("is-leak", leak);
          const name = fact.duplicate ? `${fact.displayName} (${fact.id})` : fact.displayName;
          fact.button.setAttribute("aria-label", `${name}, ${status}`);
          fact.mark.textContent = complete ? "✓" : "";
          if (selected === fact) showDetail(locked ? undefined : fact);
        }

        const total = topics.length;
        count.textContent = `${completed}/${total}`;
        count.setAttribute("aria-label", `${completed} of ${total} topics discovered`);
        // Thresholds govern how the Coach displays topics. Confirmed facts always show.
        const minimum = Math.ceil(total / 2);
        previous = { completed, minimum, total, tier: band.dataset.tier.padStart(2, "0") };
        unlocked = unlocked && completed >= minimum;
      }
      if (hideHints) showDetail();
    },
  };
}
