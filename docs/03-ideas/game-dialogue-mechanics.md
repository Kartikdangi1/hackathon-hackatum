# Game dialogue systems: knowledge, trust, timing, memory (survey 2026-11-28)

Why: games have spent 20 years making NPCs that hold fixed knowledge, reveal it depending on how you
treat them, remember what you did, and react to *when* you speak, not just what. That is our patient.
Kartik's prompt: "007 First Light has a bluff mechanism where a character can trust you or not, and
the way you lie, the time you take to lie, to reply, to ask a question matters; Cyberpunk has a
timer where the protagonist decides unless you act."

**Evidence level:** descriptions from memory (Claude's training knowledge), not re-checked this
session; treat as unverified. 007 First Light (IO Interactive, 2026) is recorded as Kartik described
it; its mechanics were not checked.

## Mechanics and what we take from each

| Game / system | Mechanic | For the patient |
| --- | --- | --- |
| **007 First Light** (per Kartik) | Bluffing; NPC trust depends on how you lie and how long you take to lie, reply or ask | Trust reacts to *timing*: long silence after he admits a fear, rapid-fire questions, interrupting → trust down; the patient's own bluff (minimised answers) is a trait (`bluff`) |
| **Cyberpunk 2077** | Timed dialogue options; if you do not choose, V acts or the scene moves on | **Silence timer**: if the doctor stays silent too long, the patient fills it in character ("Is it serious, doctor?", a nervous joke, volunteers a small thing). Anxious: short fuse; downplayer: long |
| **Telltale (The Walking Dead)** | Timed choices, silence is a choice; "Clementine will remember that" | Memory of the doctor across visits; on-screen "Thomas will remember that." when a moment changes trust |
| **L.A. Noire** | Interrogation: read the face, choose Truth/Doubt/Lie; accusing a lie needs evidence, wrong calls close lines | Calling out a minimised answer works only with a good follow-up; a blunt accusation ("you're lying about smoking") lowers trust and closes the topic |
| **Detroit: Become Human** | Live negotiation success % that moves with every line; branching flowchart shown after the scene | **Live trust meter** on the judge screen; after the visit, a flowchart of which questions unlocked which facts (debrief/feedback coach) |
| **Deus Ex: Human Revolution** | "Social boss battles"; an augment reads the NPC's personality type and suggests the approach | Feedback coach: "this patient downplays; open questions and empathy work, closed questions don't" |
| **Mass Effect** | Paragon/Renegade interrupts during dialogue; reputation gates options | Barge-in as a deliberate act; the doctor's style (warm vs rushed) accumulates into a reputation |
| **Alpha Protocol** | Timed stance choices (suave/professional/aggressive); each NPC remembers and reacts to your stance history | Per-patient memory of the doctor's stance, persona-specific reactions (the downplayer dislikes being rushed; the anxious one dislikes bluntness) |
| **Oblivion** | Persuasion minigame, disposition meter per NPC | Disposition = our trust; different approaches work on different personas |
| **Disco Elysium** | Skill checks; inner voices interject; facts gated by checks | Tier unlocks = checks against trust/rapport; the patient's inner state (fear, shame) as "inner voices" that colour replies |
| **Façade** (Mateas & Stern, 2005) | Free-typed English mapped to discourse acts; a drama manager sequences story beats | Closest precedent for free speech in: map each utterance to an act (open question, empathy, jargon, accusation) → engine decides the beat |
| **Valve dynamic dialog** (Elan Ruskin, GDC 2012) | Rule database: the line whose conditions best match the current facts wins | The have/bridge/gap gate: pick the fact/phrasing whose conditions best match the question and state |
| **Storylets / quality-based narrative** (Failbetter; Emily Short) | Content unlocks when qualities (stats) reach thresholds | Facts unlock when trust ≥ θ and the right topic is asked: our tier rules are storylets |
| **Ink, Yarn Spinner, articy:draft** | Authoring engines for branching dialogue with variables | A teacher-facing "case creator" could export to/borrow from these formats |
| **Inworld, Convai, NVIDIA ACE, Mantella (Skyrim mod)** | LLM NPCs with knowledge bases, goals, relationship memory | Same stack as ours; differentiate with the validated fact ledger and measured naturalness |

## What to build from this (mapped to our code)

1. **Doctor timing → trust** (007 First Light, L.A. Noire): the client already times every turn. Send
   to `/api/voice/plan` the doctor's reply gap after the patient spoke and whether they interrupted;
   `update_trust` (or the engine) lowers trust for long silence after an emotional disclosure, for
   interruptions and for rapid-fire questions.
2. **Silence timer** (Cyberpunk, Telltale): after the patient finishes, if the doctor is silent
   for N s (persona: anxious ~4 s, downplayer ~8 s), send a plan "the doctor is silent; fill it in
   character" + `response.create`. (Realtime's own `idle_timeout_ms` is an alternative.)
3. **"Thomas will remember that."** (Telltale) + **memory across visits**: see
   [../04-plan/patient-realism-roadmap.md](../04-plan/patient-realism-roadmap.md).
4. **Live trust meter + post-visit flowchart** (Detroit): trust is already in every plan; draw it.
   The flowchart of question → unlocked fact doubles as the feedback coach.
5. **Accusation handling** (L.A. Noire): treat "you're lying" / judgemental phrasing as a feature
   (like empathy and jargon) that lowers trust and closes the topic for a while.
