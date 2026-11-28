# Persona contrast: same disease, same doctor, different people (2026-11-28)

`python scripts/persona_contrast.py chest_pain` sends one fixed 8-line doctor script to the four personas
cast on the chest-pain case, through the real text engine (gpt-4.1-mini). Raw: `logs/persona_contrast/`.

| persona | words/reply | fillers/100w | apologies | worry/100w | minimise/100w | doubt | facts | trust end |
|---|---|---|---|---|---|---|---|---|
| downplayer | 5.5 | 2.3 | 0 | 0.0 | 18.2 | 0 | 3 | 0.53 |
| anxious | 15.1 | 5.8 | 0 | 3.3 | 5.0 | 0 | 4 | 0.73 |
| overwhelmed | 16.8 | 6.7 | 1 | 1.5 | 6.7 | 0 | 4 | 0.70 |
| sceptical | 9.8 | 3.8 | 0 | 0.0 | 3.8 | 2 | 3 | 0.40 |

Same question, four people ("What brings you in today?"):
- downplayer: "Probably nothing."
- anxious: "Uh, it's this tightness, right in the middle of my chest, like a band, when I climb stairs or walk fast."
- overwhelmed: "Uh, sorry, I'm sure it's nothing. My husband made me come."
- sceptical: "My partner insisted I come. Last time I was told it was just anxiety."

"What are you most worried it might be?": the downplayer deflects ("Pulled muscle, probably."), the anxious
patient names his father and his licence, the overwhelmed mother names her heart and who would mind the
boys, the sceptic repeats what others told her ("stress, I guess").

Found and fixed during the run: the downplayer repeated "Pulled muscle, probably." word for word; only
real backchannels ("No.", "Not really.") may now repeat (`engine_api.BACKCHANNEL`).
