import os
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

# Resolve absolute paths to ensure the .env file is found safely
script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
env_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path=env_path)

class HealedSelector(BaseModel):
    """The structured schema for our repaired UI selector."""
    new_selector: str = Field(description="The newly generated, valid CSS selector targeting the correct element.")
    confidence: int = Field(description="Confidence score from 0-100 that this selector targets the right element.")
    explanation: str = Field(description="Brief reasoning of why this element matches the original semantic intent.")

class RecoveryAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(f"❌ GEMINI_API_KEY is missing! Check your .env file at {project_root}")

        # Initialize Gemini using the stable 1.5-flash model
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash", 
            temperature=0.1, # Low temperature for analytical precision
            api_key=api_key
        ).with_structured_output(HealedSelector)
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an elite QA Automation Self-Healing Agent. A web UI test just failed because a "
                "CSS selector changed. Your job is to analyze the provided HTML DOM snippet and the original "
                "semantic intent of the action, and output a robust, updated CSS selector to heal the test."
            )),
            ("human", (
                "### Original Broken Selector:\n{broken_selector}\n\n"
                "### Semantic Intent (What we were trying to do):\n{intent}\n\n"
                "### Current Scraped DOM Snippet:\n{dom_snippet}\n\n"
                "Identify the new CSS selector for this element."
            ))
        ])

    def heal_selector(self, broken_selector: str, intent: str, dom_snippet: str) -> HealedSelector:
        """
        Analyzes the broken state and generates a healed selector.
        """
        chain = self.prompt | self.llm
        result = chain.invoke({
            "broken_selector": broken_selector,
            "intent": intent,
            "dom_snippet": dom_snippet
        })
        return result