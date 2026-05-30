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
        chain = self.prompt | self.llm
        result = chain.invoke(
            {
                "action": raw_action["action"],
                "target": raw_action["target"],
                "selector": raw_action["selector"]
            },
            config={"run_name": "Phase3_Intent_Extractor"}  # LangSmith Tag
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
        for action in raw_actions:
            retry_count = 0
            max_retries = 3
            success = False
            
            while not success and retry_count < max_retries:
                try:
                    semantic_action = self.extract_intent(action)
                    semantic_workflow.append(semantic_action)
                    success = True
                    time.sleep(4) 
                except Exception as e:
                    if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
                        retry_count += 1
                        wait_time = retry_count * 15
                        print(f"\n Rate limit hit! Waiting {wait_time}s ({retry_count}/{max_retries})...")
                        time.sleep(wait_time)
                    else:
                        raise e
            
            if not success:
                print("❌ Failed to process action due to strict rate limiting.")
                return