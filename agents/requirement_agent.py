import os
from pydantic import BaseModel, Field
from typing import List, Optional, Dict
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
env_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path=env_path)

class ValidationRule(BaseModel):
    rule_type: str = Field(description="The category of the rule: 'mathematical_formula', 'conditional_logic', 'comparative_check', or 'element_visibility'.")
    name: str = Field(description="Unique snake_case identifier for this check (e.g., 'coupon_reduces_price', 'free_shipping_rule', 'total_calculation').")
    description: str = Field(description="A plain explanation of what this rule validates.")
    
    formula: Optional[str] = Field(None, description="Equation/expression to evaluate, e.g., 'discounted_price < original_price' or 'total == subtotal + tax + shipping'. Use standard python operators.")
    condition: Optional[str] = Field(None, description="Conditional logic trigger, e.g., 'subtotal > 100'.")
    consequent: Optional[str] = Field(None, description="Expected consequence if condition is met, e.g., 'shipping == 0'.")
    
    variables: Dict[str, str] = Field(
        description="A dictionary mapping algebraic variable names used in formulas/conditions to their corresponding CSS/HTML selectors or IDs. "
                    "For e-commerce pages, map to standard class names like '.original-price', '.discounted-price', '.subtotal', '.tax', '.shipping', '.total'."
    )

class ParsedRequirements(BaseModel):
    rationale: str = Field(description="Explanation of how the agent structured the requirements document into rules.")
    rules: List[ValidationRule] = Field(description="List of structured validation rules.")

class RequirementAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in environment variables.")
        
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash",
            temperature=0.1,
            max_retries=1,
            api_key=api_key
        ).with_structured_output(ParsedRequirements)
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an elite QA Product Requirements Agent. Your task is to analyze plain-text "
                "product requirement documentation and compile them into structured validation rules "
                "that our automation engine can run on an e-commerce shopping cart/checkout page.\n\n"
                "When mapping variables to CSS selectors, assume standard web selectors such as:\n"
                "- Original Price: '.original-price'\n"
                "- Discounted Price: '.discounted-price' or '.price'\n"
                "- Subtotal: '.subtotal-val'\n"
                "- Tax: '.tax-val'\n"
                "- Shipping: '.shipping-val'\n"
                "- Total: '.total-val'\n"
                "If requirements don't map to these, guess the selector based on standard practices or element names."
            )),
            ("human", (
                "### Plain-Text Product Requirements:\n{raw_text}\n\n"
                "Convert these requirements into structured validation rules."
            ))
        ])

    def parse_requirements(self, raw_text: str) -> ParsedRequirements:
        try:
            chain = self.prompt | self.llm
            return chain.invoke(
                {"raw_text": raw_text},
                config={"run_name": "Phase8_Requirement_Parsing"}
            )
        except Exception as e:
            err_str = str(e)
            if "429" in err_str or "quota" in err_str.lower() or "limit" in err_str.lower() or "RESOURCE_EXHAUSTED" in err_str:
                # Load standard template rules corresponding to standard cart requirements
                fallback_rules = [
                    ValidationRule(
                        rule_type="comparative_check",
                        name="coupon_reduces_price",
                        description="Validates that the discounted price is strictly less than the original price.",
                        formula="discounted_price < original_price",
                        variables={"discounted_price": ".discounted-price", "original_price": ".original-price"}
                    ),
                    ValidationRule(
                        rule_type="conditional_logic",
                        name="free_shipping_over_100",
                        description="Validates free shipping above $100.",
                        condition="subtotal > 100",
                        consequent="shipping == 0",
                        variables={"subtotal": ".subtotal-val", "shipping": ".shipping-val"}
                    ),
                    ValidationRule(
                        rule_type="conditional_logic",
                        name="standard_shipping_under_100",
                        description="Validates standard shipping under $100.",
                        condition="subtotal <= 100",
                        consequent="shipping == 10",
                        variables={"subtotal": ".subtotal-val", "shipping": ".shipping-val"}
                    ),
                    ValidationRule(
                        rule_type="mathematical_formula",
                        name="total_calculation",
                        description="Validates total = subtotal + tax + shipping.",
                        formula="total == subtotal + tax + shipping",
                        variables={"total": ".total-val", "subtotal": ".subtotal-val", "tax": ".tax-val", "shipping": ".shipping-val"}
                    )
                ]
                return ParsedRequirements(
                    rationale=f"⚠️ [Rate Limit Fallback] Structured rules loaded from local template due to Gemini API rate limit (429). Original error: {err_str}",
                    rules=fallback_rules
                )
            raise e

if __name__ == "__main__":
    agent = RequirementAgent()
    sample_text = (
        "- Coupon reduces price: discounted price must be strictly less than original price\n"
        "- Shipping is free when subtotal is greater than $100, otherwise shipping is $10\n"
        "- Total is equal to subtotal plus tax plus shipping"
    )
    result = agent.parse_requirements(sample_text)
    print(f"Parsed {len(result.rules)} rules:")
    for rule in result.rules:
        print(f"\n- Rule: {rule.name} ({rule.rule_type})")
        print(f"  Description: {rule.description}")
        print(f"  Variables: {rule.variables}")
        if rule.formula:
            print(f"  Formula: {rule.formula}")
        if rule.condition:
            print(f"  Condition: {rule.condition} -> {rule.consequent}")
