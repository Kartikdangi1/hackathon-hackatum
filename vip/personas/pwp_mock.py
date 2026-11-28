"""Scripted model fixture for exercising the pinned PWP protocol locally."""

import json
import re


_QUESTION_FIELDS = (
    (("brings you in",), ("chiefcomplaint",)),
    (("what worries",), ("authorized_context", "chiefcomplaint")),
    (("diagnosed", "emergency care"), ("medical_history",)),
    (("inhaler", "medicine", "medication"), ("medication",)),
    (("fever", "phlegm"), ("present_illness_negative",)),
    (("first start", "feel like", "woken", "bring on"), ("present_illness_positive",)),
)


def _fields(question):
    question = question.casefold()
    for phrases, fields in _QUESTION_FIELDS:
        if any(phrase in question for phrase in phrases):
            return fields
    return ()


class MockPWPClient:
    """Return fixture values in the upstream formats without model inference."""

    model = "scripted-pwp"

    async def generate_response(
        self, prompt, system_instruction=None, outlines_class=None, sampling_kwargs=None,
    ):
        text = prompt if isinstance(prompt, str) else prompt[-1]["content"]
        if outlines_class is not None and "approved" in outlines_class.model_fields:
            review = json.loads(text)
            candidate = review["candidate"].strip()
            fields = [field for field, value in review["authorized"].items() if value.strip() == candidate]
            response = outlines_class(
                approved=bool(fields) or candidate in {"I’m not sure.", "I'm not sure."},
                expressed_fields=fields,
            )
        elif outlines_class is not None:
            available_text, _, question_text = text.partition("Doctor's Question:\n")
            available = available_text.split("Available case description fields:\n", 1)[-1]
            allowed_fields = {field.strip() for field in available.split(",")}
            question = question_text.split("\n\nTask:", 1)[0]
            form = "statement"
            if question.rstrip().endswith("?"):
                form = "polar" if question.rstrip().endswith("right?") else "open"
            response = outlines_class(
                fields=[field for field in _fields(question) if field in allowed_fields], form=form,
            )
        elif system_instruction is not None:
            profile = dict(re.findall(r"^(?:    |\t)(\w+): ([^\n]*)", system_instruction, re.MULTILINE))
            values = [profile.get(field, "").strip() for field in _fields(text)]
            answer = next((value for value in values if value and value.casefold() != "unknown"), "I’m not sure.")
            response = f"<response>{answer}</response>"
        elif "<phrase>" in text:
            value = text.rsplit("\nInput: ", 1)[-1].split("\nOutput:", 1)[0]
            # Echo the final input, including any apostrophes inside the authored value.
            answer = value.partition("'")[2].rpartition("'")[0]
            response = f"<phrase>{answer}</phrase>"
        elif "<prior_belief>" in text:
            response = "<prior_belief>I am unsure what is causing this.</prior_belief>"
        elif "<state>" in text:
            response = "<state>Concerned about the symptoms.</state>"
        elif "<role>" in text:
            complaint = re.search(r"^\tchiefcomplaint: [^\n]*", text, re.MULTILINE)
            role = "Answer conversationally from the provided patient profile."
            if complaint:
                role += "\n" + complaint.group()
            response = f"<role>{role}</role>"
        else:
            raise ValueError("Unrecognized prompt in the scripted PWP fixture.")
        return {"response": response}
