# Notice: PatientsWithPersonality (PWP)

The HEXACO personality content of the patient personas (`hexaco` levels, `behavioral_role`, `emotional_state`,
CEFR level, the disclosure idea: lifestyle facts truthful or downplayed by Honesty-Humility, medical detail exact or
fuzzy by Conscientiousness) in `vip/data/personas.json`, `vip/persona_spec.py` and the mood machine design in
`vip/mood.py` follow **PatientsWithPersonality** by Moritz Schlager et al.
(https://github.com/mo374z/PatientsWithPersonality, paper arXiv:2606.17441): HEXACO trait levels (1 to 3),
one-time initialisation of a behavioural role, emotional state and prior belief. The field-classifier prompt in
`scripts/classifier_eval.py` (if present on a branch) is adapted from PWP's `PWP_CLASS`. Role texts, variants and
persona specs were written for this project and are not copied from PWP. The disclosure itself is decided by the
fact gate in `vip/engine.py`, not by PWP code.

PWP software is MIT licensed:

MIT License

Copyright (c) 2026 Moritz Schlager

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
