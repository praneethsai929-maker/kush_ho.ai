import os
from dotenv import load_dotenv
from google import genai
from langsmith import wrappers

# 1. Load the variables from the .env file into your environment
load_dotenv()

def main():
    # 2. Now genai.Client() will successfully find GEMINI_API_KEY
    gemini_client = genai.Client()

    client = wrappers.wrap_gemini(
        gemini_client,
        tracing_extra={
            "tags": ["gemini", "python"],
            "metadata": {
                "integration": "google-genai",
            },
        },
    )

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents="Explain quantum computing in simple terms.",
    )

    print(response.text)

if __name__ == "__main__":
    main()