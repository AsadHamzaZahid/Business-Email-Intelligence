from backend.core.config import settings
from backend.services.llm_client import get_groq_client

client = get_groq_client()

response = client.chat.completions.create(
    model=settings.groq_model,
    messages=[
        {
            "role": "system",
            "content": "You are an assistant analyzing business emails."
        },
        {
            "role": "user",
            "content": """
            Analyze this synthetic email:

            Subject: Urgent project proposal

            From: client@example.com

            Body:
            We are interested in your software development services.
            Please send us a project proposal by Friday.
            We would like to discuss the project next week.
            """
        }
    ],
    max_completion_tokens=2000,
)

choice = response.choices[0]

print("--- GROQ INFERENCE RESULT ---")
print(choice.message.content)

print("\n--- GENERATION METADATA ---")
print("Model:", response.model)
print("Finish reason:", choice.finish_reason)
print("Completion tokens:", response.usage.completion_tokens)
print("Inference: SUCCESS")
