from backend.services.llm_client import get_groq_client
from backend.core.config import settings

client = get_groq_client()

print("Connecting to Groq...")

models = client.models.list()
model_ids = [model.id for model in models.data]

print("API connection: SUCCESS")
print("Selected model:", settings.groq_model)

if settings.groq_model in model_ids:
    print("Selected model availability: CONFIRMED")
else:
    print("Selected model availability: NOT CONFIRMED")
    print("Available GPT-OSS models:")
    for model_id in model_ids:
        if "gpt-oss" in model_id:
            print(model_id)
