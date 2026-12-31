import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Dict, Any
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
env_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path=env_path)

class RegeneratedTestData(BaseModel):
    rationale: str = Field(description="Brief explanation of why this data matches the constraints.")
    updated_fields: Dict[str, Any] = Field(description="Key-value pairs of the fields that needed regeneration.")

class DataGenerationAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables.")
        
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash",
            temperature=0.2, 
            max_retries=1,
            api_key=api_key
        ).with_structured_output(RegeneratedTestData)
        
        self.prompt_template = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert QA Automation Data Agent. A test has failed due to a data constraint. "
                "Analyze the runtime error, understand the data input constraints, and generate "
                "completely fresh, synthetic test data that satisfies all criteria and avoids the failure."
            )),
            ("human", (
                "### Test Case Context:\n{test_context}\n\n"
                "### Failed Field(s):\n{failed_fields}\n\n"
                "### Runtime Error Message:\n{error_message}\n\n"
                "Generate the corrected data fields adhering strictly to formatting rules."
            ))
        ])

    def generate_remediation_data(self, test_context: str, failed_fields: list, error_message: str) -> RegeneratedTestData:
        try:
            chain = self.prompt_template | self.llm
            return chain.invoke(
                {
                    "test_context": test_context,
                    "failed_fields": ", ".join(failed_fields),
                    "error_message": error_message
                },
                config={"run_name": "Phase4_Data_Remediation"}  # LangSmith Tag
            )
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "quota" in err_str.lower() or "limit" in err_str.lower() or "RESOURCE_EXHAUSTED" in err_str:
                import random
                updated = {}
                for f in failed_fields:
                    if f == "email":
                        updated["email"] = f"qa_user_{random.randint(10000, 99999)}@company.com"
                    elif f == "username":
                        updated["username"] = f"qa_user_{random.randint(10000, 99999)}"
                    elif f == "password":
                        updated["password"] = f"SecureP@ssw0rd{random.randint(100, 999)}!"
                    else:
                        updated[f] = f"fallback_val_{random.randint(10, 99)}"
                return RegeneratedTestData(
                    rationale=f"⚠️ [Rate Limit Fallback] Synthesized unique values locally due to Gemini quota exhaustion (429). Original error: {err_str}",
                    updated_fields=updated
                )
            raise e