from dataclasses import dataclass
from datetime import date

from backend.core.config import settings
from backend.prompts import SYSTEM_PROMPT
from backend.schemas.email_intelligence import EmailIntelligenceOutput
from backend.services.llm_client import get_groq_client
from backend.services.priority_service import calculate_priority_score


@dataclass
class EmailIntelligenceResult:
    analysis: EmailIntelligenceOutput
    priority_score: int | None


def analyze_email(
    email_text: str,
    reference_date: date | None = None,
) -> EmailIntelligenceResult:
    """Analyze an email and calculate its deterministic priority."""

    email_text = email_text.strip()

    if not email_text:
        raise ValueError("Email text cannot be empty.")

    if reference_date is None:
        reference_date = date.today()

    response = get_groq_client().chat.completions.create(
        model=settings.groq_model,
        messages=[
            {
                "role": "system",
                "content": SYSTEM_PROMPT.format(
                    reference_date=reference_date.isoformat()
                ),
            },
            {
                "role": "user",
                "content": email_text,
            },
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "email_intelligence",
                "strict": True,
                "schema": EmailIntelligenceOutput.model_json_schema(),
            },
        },
        max_completion_tokens=3072,
    )

    message = response.choices[0].message

    if getattr(message, "refusal", None):
        raise RuntimeError(message.refusal)

    if not message.content:
        raise RuntimeError("Empty model response.")

    analysis = EmailIntelligenceOutput.model_validate_json(
        message.content
    )

    return EmailIntelligenceResult(
        analysis=analysis,
        priority_score=calculate_priority_score(
            analysis.urgency,
            analysis.business_impact,
        ),
    )
