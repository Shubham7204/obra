# LLM Integration

## Initial Provider

The application will use Google's Gemini API for the first version.

### Model

- gemini-3.1-flash-lite

### SDK

- google-genai

Install:

```bash
pip install google-genai
```

## Authentication

The backend should read the API key from an environment variable.

```text
GEMINI_API_KEY=<your_api_key>
```

## Integration Requirements

- All AI requests should originate from the FastAPI backend.
- Never expose the API key to the frontend.
- Implement the integration behind an `LLMProvider` interface.
- The initial implementation should be `GeminiProvider`.
- Future providers (OpenAI, Anthropic, Ollama, etc.) should be swappable without changing business logic.

## Primary Responsibility

The model will convert long-form content into structured carousel data by:

- Extracting key stories
- Generating concise headlines
- Writing short summaries
- Assigning relevant tags
- Grouping stories into carousel cards
- Producing structured JSON for the editor

## Starting Point

Use the official Google GenAI SDK as the initial implementation.

Reference implementation:

```python
# Official Google GenAI example
from google import genai

client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])

response = client.models.generate_content(
    model="gemini-3.1-flash-lite",
    contents="..."
)
```

The implementation may evolve, but it should remain compatible with the official SDK.