import json
import os
import time
from pydantic import BaseModel, Field
from typing import List
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import PromptTemplate

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
env_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path=env_path)

class SemanticIntent(BaseModel):
    purpose: str = Field(..., description="The semantic intent of the action.")
    fallback_labels: List[str] = Field(..., description="A list of 2-3 visual text labels or ARIA labels.")

class IntentExtractor:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(f"❌ GEMINI_API_KEY is missing! Ensure your file is named exactly '.env' at: {project_root}")

        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash", 
            temperature=0,
            max_retries=1,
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
        chain = self.prompt | self.llm
        result = chain.invoke(
            {
                "action": raw_action["action"],
                "target": raw_action["target"],
                "selector": raw_action["selector"]
            },
            config={"run_name": "Phase3_Intent_Extractor"}
        )
        
        return {
            "action": raw_action["action"],
            "semantic_intent": result.purpose,
            "fallback_labels": result.fallback_labels,
            "original_target": raw_action["target"],
            "original_selector": raw_action["selector"] 
        }

    def process_workflow(self, test_name):
        input_file = os.path.join(project_root, "recordings", f"{test_name}.json")
        output_file = os.path.join(project_root, "recordings", f"{test_name}_semantic.json")

        if not os.path.exists(input_file):
            print(f"❌ Error: {input_file} not found.")
            return

        with open(input_file, "r", encoding="utf-8") as f:
            raw_actions = json.load(f)

        print(f"\n🧠 Abstracting {len(raw_actions)} raw actions into semantic intents...")
        
        semantic_workflow = []
        for index, action in enumerate(raw_actions):
            retry_count = 0
            max_retries = 3
            success = False
            
            # Format to match what Orchestrator expects (step, intent, selector, value)
            formatted_action = {
                "step": index,
                "value": "coder_praneeth@company.com" if "register" in action["selector"] else ""
            }
            
            while not success and retry_count < max_retries:
                try:
                    semantic_result = self.extract_intent(action)
                    formatted_action["intent"] = semantic_result["semantic_intent"]
                    formatted_action["selector"] = semantic_result["original_selector"]
                    semantic_workflow.append(formatted_action)
                    success = True
                    time.sleep(4) 
                except Exception as e:
                    if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                        retry_count += 1
                        wait_time = retry_count * 15
                        print(f"\n⚠️ Rate limit hit! Waiting {wait_time}s ({retry_count}/{max_retries})...")
                        time.sleep(wait_time)
                    else:
                        print(f"❌ Unexpected error processing action: {e}")
                        raise e
            
            if not success:
                print("❌ Failed to process action due to strict rate limiting.")
                return

        # Wrap in Orchestrator format
        final_output = {
            "test_case_name": test_name,
            "context": "E-commerce searching and user login registration flow.",
            "actions": semantic_workflow
        }

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(final_output, f, indent=4)

        print(f"\n✅ Semantic workflow successfully saved to: {output_file}")

if __name__ == "__main__":
    test_case = input("Enter the name of the test case to abstract: ").strip()
    if test_case:
        extractor = IntentExtractor()
        extractor.process_workflow(test_case)