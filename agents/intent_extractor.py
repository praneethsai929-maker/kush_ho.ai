import json
import os
import time
from pydantic import BaseModel, Field
from typing import List
from dotenv import load_dotenv

# --- GOOGLE GEN AI IMPORTS ---
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate

# 1. Resolve absolute paths to ensure the .env file is found from any directory
script_dir = os.path.dirname(os.path.abspath(__file__))  # location of intent_extractor.py (agents/)
project_root = os.path.dirname(script_dir)               # location of the project root
env_path = os.path.join(project_root, ".env")

print(f"DEBUG: Looking for .env file at: {env_path}")
print(f"DEBUG: Does .env file exist? {os.path.exists(env_path)}")

# Load the environment variables from the verified path
load_dotenv(dotenv_path=env_path)

# 2. Define the structured Pydantic schema for Gemini's output
class SemanticIntent(BaseModel):
    """The structured schema we force the LLM to return."""
    purpose: str = Field(..., description="The semantic intent of the action, e.g., 'submit_login', 'enter_password', 'search_product'")
    fallback_labels: List[str] = Field(..., description="A list of 2-3 visual text labels or ARIA labels that could identify this element on the screen")

class IntentExtractor:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        
        if not api_key:
            print("\nDEBUG: Python environment variables available:")
            print(list(os.environ.keys())[:10])
            raise ValueError(f"❌ GEMINI_API_KEY is missing! Ensure your file is named exactly '.env' at: {project_root}")

        # Initialize Gemini using the stable 1.5-flash model to mitigate free-tier constraints
        # Temperature is set to 0 for strict analytical JSON extraction
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash", 
            temperature=0,
            api_key=api_key
        ).with_structured_output(SemanticIntent)
        
        self.prompt = PromptTemplate.from_template(
            "You are an expert QA automation engineer. Convert this raw browser interaction into a semantic intent.\n\n"
            "Raw Action Type: {action}\n"
            "Target Text/Value Involved: {target}\n"
            "Raw CSS Selector Used: {selector}\n\n"
            "Analyze the element and determine its primary business purpose and visual fallbacks."
        )

    def extract_intent(self, raw_action):
        print(f"Analyzing raw selector: {raw_action['selector']} ...")
        
        chain = self.prompt | self.llm
        result = chain.invoke({
            "action": raw_action["action"],
            "target": raw_action["target"],
            "selector": raw_action["selector"]
        })
        
        return {
            "action": raw_action["action"],
            "semantic_intent": result.purpose,
            "fallback_labels": result.fallback_labels,
            "original_target": raw_action["target"],
            "original_selector": raw_action["selector"] 
        }

    def process_workflow(self, test_name):
        input_file = os.path.join("recordings", f"{test_name}.json")
        output_file = os.path.join("recordings", f"{test_name}_semantic.json")

        if not os.path.exists(input_file):
            print(f"❌ Error: {input_file} not found. Did you record it yet?")
            return

        with open(input_file, "r", encoding="utf-8") as f:
            raw_actions = json.load(f)

        print(f"\n🧠 Abstracting {len(raw_actions)} raw actions into semantic intents via Gemini...")
        
        semantic_workflow = []
        for action in raw_actions:
            retry_count = 0
            max_retries = 3
            success = False
            
            while not success and retry_count < max_retries:
                try:
                    # Execute extraction step
                    semantic_action = self.extract_intent(action)
                    semantic_workflow.append(semantic_action)
                    success = True
                    
                    # Essential 4-second delay between steps to respect free tier rate limits
                    time.sleep(4) 
                    
                except Exception as e:
                    # Intercept rate limit errors and execute backoff logic
                    if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                        retry_count += 1
                        wait_time = retry_count * 15  # Incremental backoff (15s, 30s, etc.)
                        print(f"\n Rate limit hit! Free tier quota exhausted. Waiting {wait_time} seconds before retry ({retry_count}/{max_retries})...")
                        time.sleep(wait_time)
                    else:
                        print(f"❌ Unexpected error processing action: {e}")
                        raise e
            
            if not success:
                print(f"❌ Failed to process action after {max_retries} retries due to strict rate limiting.")
                return

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(semantic_workflow, f, indent=2)

        print(f"\n✅ Semantic workflow successfully saved to: {output_file}")

if __name__ == "__main__":
    test_case = input("Enter the name of the test case to abstract (e.g., saucedemo_login): ").strip()
    if test_case:
        extractor = IntentExtractor()
        extractor.process_workflow(test_case)