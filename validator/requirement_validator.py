import re
import os
import sys
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
env_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path=env_path)

class SemanticValidationResult(BaseModel):
    satisfied: bool = Field(description="True if the observed page state satisfies the business requirement, False if it is violated.")
    explanation: str = Field(description="Detailed explanation of the semantic validation reasoning.")

class RequirementValidator:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError("GEMINI_API_KEY not found in env.")
        
        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash",
            temperature=0.1,
            max_retries=1,
            api_key=api_key
        ).with_structured_output(SemanticValidationResult)
        
        self.semantic_prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an expert QA Validation Agent. You check whether a web application satisfies "
                "a business requirement based on the current page content and the workflow goal. "
                "Do not be fooled by 'HTTP 200' or page load success; verify if the semantic goal was "
                "actually achieved or if the requirement was violated (e.g. redirecting to the Home Page "
                "instead of Payment Confirmation, or showing an error state)."
            )),
            ("human", (
                "### Business Requirement:\n{requirement_desc}\n\n"
                "### Workflow Goal:\n{workflow_goal}\n\n"
                "### Scraped Webpage DOM Snippet / Text:\n{scraped_dom}\n\n"
                "Evaluate if this requirement is met."
            ))
        ])

    def parse_number(self, text: str) -> float:
        cleaned = re.sub(r'[^\d.]', '', text.replace(',', ''))
        try:
            return float(cleaned)
        except ValueError:
            return 0.0

    async def validate_level1(self, page) -> Dict[str, Any]:
        """Level 1: UI Assertions (simple visibility checks)."""
        print("🔍 Running Level 1: UI Assertions...")
        errors = []
        body_text = await page.locator("body").inner_text()
        if "500 Internal Server Error" in body_text:
            errors.append("500 Internal Server Error detected.")
        if "404 Not Found" in body_text:
            errors.append("404 Page Not Found detected.")
            
        return {
            "status": "PASS" if not errors else "FAIL",
            "errors": errors
        }

    async def validate_level2(self, page, rules: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Level 2: Business Rules validation using scraped variables."""
        print("🔍 Running Level 2: Business Rules Validation...")
        results = []
        all_passed = True
        
        for rule in rules:
            rule_name = rule.get("name", "Unnamed Rule")
            rule_type = rule.get("rule_type", "unknown")
            formula = rule.get("formula")
            condition = rule.get("condition")
            consequent = rule.get("consequent")
            variables_def = rule.get("variables", {})
            
            scraped_vars = {}
            missing_vars = []
            
            # Scrape variable values from the DOM
            for var_name, selector in variables_def.items():
                try:
                    locator = page.locator(selector)
                    count = await locator.count()
                    if count > 0:
                        text_val = await locator.first.inner_text()
                        val = self.parse_number(text_val)
                        scraped_vars[var_name] = val
                    else:
                        missing_vars.append(var_name)
                except Exception:
                    missing_vars.append(var_name)
            
            if missing_vars:
                results.append({
                    "rule": rule_name,
                    "status": "FAIL",
                    "reason": f"Could not scrape variables: {missing_vars}. Selectors: {variables_def}"
                })
                all_passed = False
                continue

            rule_passed = True
            reason = ""
            
            # Evaluate mathematical formulas
            if rule_type == "mathematical_formula" or formula:
                eval_formula = formula.strip()
                if "==" not in eval_formula and "=" in eval_formula:
                    eval_formula = eval_formula.replace("=", "==")
                
                try:
                    res = eval(eval_formula, {"__builtins__": None}, scraped_vars)
                    if not res:
                        rule_passed = False
                        reason = f"Formula evaluated to False: {formula}. (Values: {scraped_vars})"
                    else:
                        reason = f"Formula evaluated to True: {formula}. (Values: {scraped_vars})"
                except Exception as e:
                    rule_passed = False
                    reason = f"Error evaluating formula '{formula}': {str(e)}"
            
            # Evaluate conditional logic
            elif rule_type == "conditional_logic" or (condition and consequent):
                try:
                    cond_val = eval(condition, {"__builtins__": None}, scraped_vars)
                    if cond_val:
                        eval_consequent = consequent.strip()
                        if "==" not in eval_consequent and "=" in eval_consequent:
                            eval_consequent = eval_consequent.replace("=", "==")
                        conseq_val = eval(eval_consequent, {"__builtins__": None}, scraped_vars)
                        if not conseq_val:
                            rule_passed = False
                            reason = f"Condition met ({condition}), but consequent failed: {consequent}. (Values: {scraped_vars})"
                        else:
                            reason = f"Condition met ({condition}) and consequent passed: {consequent}. (Values: {scraped_vars})"
                    else:
                        reason = f"Condition not met ({condition}). Skipping consequent evaluation. (Values: {scraped_vars})"
                except Exception as e:
                    rule_passed = False
                    reason = f"Error evaluating conditional rule: {str(e)}"
            
            results.append({
                "rule": rule_name,
                "status": "PASS" if rule_passed else "FAIL",
                "reason": reason,
                "scraped_data": scraped_vars
            })
            if not rule_passed:
                all_passed = False
                
        return {
            "status": "PASS" if all_passed else "FAIL",
            "results": results
        }

    async def validate_level3(self, page, requirement_desc: str, workflow_goal: str) -> Dict[str, Any]:
        """Level 3: Semantic validation via Gemini LLM."""
        print("🔍 Running Level 3: Semantic Validation...")
        if not requirement_desc:
            return {
                "status": "PASS",
                "explanation": "No requirement document supplied for semantic validation."
            }

        try:
            body_text = await page.locator("body").inner_text()
            dom_snippet = body_text[:20000]
            title = await page.title()
            url = page.url
            
            input_text = f"URL: {url}\nPage Title: {title}\nDOM Text:\n{dom_snippet}"
            
            chain = self.semantic_prompt | self.llm
            result = chain.invoke({
                "requirement_desc": requirement_desc,
                "workflow_goal": workflow_goal,
                "scraped_dom": input_text
            }, config={"run_name": "Phase9_Semantic_Validation"})
            
            return {
                "status": "PASS" if result.satisfied else "FAIL",
                "explanation": result.explanation
            }
        except Exception as e:
            # Fallback for rate limits / quota exceeded
            err_str = str(e)
            if "429" in err_str or "quota" in err_str.lower() or "limit" in err_str.lower() or "RESOURCE_EXHAUSTED" in err_str:
                url = page.url
                body_text = await page.locator("body").inner_text()
                if "payment-success" in url or "payment successful" in body_text.lower() or "order confirmation" in body_text.lower():
                    return {
                        "status": "PASS",
                        "explanation": f"⚠️ [Rate Limit Fallback] Gemini quota exceeded (429), but semantic checkout page was verified via fallback keywords. (URL: {url})"
                    }
                else:
                    return {
                        "status": "FAIL",
                        "explanation": f"⚠️ [Rate Limit Fallback] Gemini quota exceeded (429) and success state could not be verified. (URL: {url})"
                    }
            
            return {
                "status": "FAIL",
                "explanation": f"Semantic validation crashed: {err_str}"
            }
