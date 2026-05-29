import os
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import Dict, Any
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

# Load environment variables
load_dotenv()

class RegeneratedTestData(BaseModel):
    rationale: str = Field(description="Brief explanation of why this data matches the constraints.")
    updated_fields: Dict[str, Any] = Field(description="Key-value pairs of the fields that needed regeneration.")

class DataGenerationAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables.")
        
        # Utilizing the stable 1.5-flash model confirmed in Phase 3
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-2.5-flash",
            temperature=0.2, # Slightly higher temperature for realistic data variance
            api_key=api_key
        ).with_structured_output(RegeneratedTestData)
        
        self.prompt_template = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert QA Automation Data Agent.\n"
                "Your job is to analyze a runtime test failure error, understand the data input constraints, "
                "and generate completely fresh, synthetic test data that satisfies all criteria and avoids the failure."
            )),
            ("human", (
                "### Test Case Context:\n{test_context}\n\n"
                "### Failed Field(s):\n{failed_fields}\n\n"
                "### Runtime Error Message:\n{error_message}\n\n"
                "Generate the corrected data fields adhering strictly to formatting rules."
            ))
        ])

    def generate_remediation_data(self, test_context: str, failed_fields: list, error_message: str) -> RegeneratedTestData:
        """
        Analyzes a test error and yields new valid fields.
        """
        chain = self.prompt_template | self.llm
        result = chain.invoke({
            "test_context": test_context,
            "failed_fields": ", ".join(failed_fields),
            "error_message": error_message
        })
        return result

# Quick local verification block
if __name__ == "__main__":
    agent = DataGenerationAgent()
    
    # Mocking an input duplication error (e.g., user registration)
    sample_context = "User Sign-up Flow Test. Registration form requires username, email, and password."
    sample_failed_fields = ["email"]
    sample_error = "GraphQL error: Key (email)=(sam_verify@company.com) already exists in table 'users'."
    
    print("🤖 Simulating data remediation request...")
    remediation = agent.generate_remediation_data(
        test_context=sample_context,
        failed_fields=sample_failed_fields,
        error_message=sample_error
    )
    
    print("\n✨ Remediation Strategy:")
    print(f"Rationale: {remediation.rationale}")
    print(f"New Data:  {remediation.updated_fields}")