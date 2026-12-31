import os
import json
import asyncio
from datetime import datetime
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

from agents.data_generator import DataGenerationAgent
from agents.recovery_agent import RecoveryAgent
from agents.memory_agent import MemoryAgent
from validator.requirement_validator import RequirementValidator
from database.db_utils import save_workflow, save_report

class UnifiedTestOrchestrator:
    def __init__(self):
        print("🤖 Initializing Live Autonomous QA Orchestrator...")
        self.data_agent = DataGenerationAgent()
        self.recovery_agent = RecoveryAgent()
        self.memory_agent = MemoryAgent()
        self.validator = RequirementValidator()

    async def run_live_workflow(self, workflow: dict, requirement_desc: str = "", rules: list = None, log_callback=None) -> dict:
        test_case_name = workflow.get("test_case_name", "Unknown")
        starting_url = workflow.get("starting_url")
        actions = workflow.get("actions", [])
        
        print(f"🏃 Starting Live Execution: '{test_case_name}'")
        
        report_steps = []
        healed_selectors_count = 0
        data_regenerations = []
        overall_status = "PASS"
        screenshot_filename = f"{test_case_name}_{int(datetime.now().timestamp())}.png"
        
        # Ensure static screenshots directory exists
        os.makedirs(os.path.join("ui", "screenshots"), exist_ok=True)
        screenshot_path = os.path.join("ui", "screenshots", screenshot_filename)
        web_screenshot_path = f"/screenshots/{screenshot_filename}"
        
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True) # Run headless by default for background execution, but can support non-headless
            context = await browser.new_context(viewport={"width": 1280, "height": 800})
            page = await context.new_page()
            
            # Start a log buffer for real-time tracking
            logs = []
            def log_event(msg):
                print(msg)
                formatted = f"[{datetime.now().strftime('%H:%M:%S')}] {msg}"
                logs.append(formatted)
                if log_callback:
                    log_callback(formatted)

            log_event(f"Navigating to {starting_url}...")
            await page.goto(starting_url)
            await page.wait_for_timeout(1000)

            level2_results = {}

            for idx, action in enumerate(actions):
                step_num = action.get("step", idx)
                intent = action.get("intent", "No intent specified")
                original_selector = action.get("selector")
                value = action.get("value", "")
                
                # Check memory for generated data fallback
                if value:
                    failed_field = "email" if "email" in original_selector else ("username" if "user" in original_selector else "password")
                    latest_data = self.memory_agent.get_latest_generated_data(f"signup_{failed_field}")
                    if latest_data and failed_field in latest_data:
                        log_event(f"🧠 Applied previously generated test data from memory: `{latest_data[failed_field]}`")
                        value = latest_data[failed_field]
                
                log_event(f"▶️ Step {step_num}: [{intent}]")
                
                # 1. Memory lookup for selector healing
                current_selector = self.memory_agent.lookup_healed_selector(original_selector)
                if current_selector:
                    log_event(f"🧠 Applied previously healed selector from memory: `{current_selector}`")
                else:
                    current_selector = original_selector

                executed = False
                healing_applied = False
                healing_detail = None
                data_fixed = False
                
                # We attempt to execute, and retry if data validation errors are detected
                for retry in range(2):
                    log_event(f"🔍 Locating selector: `{current_selector}`")
                    try:
                        locator = page.locator(current_selector)
                        await locator.wait_for(state="visible", timeout=3000)
                        
                        # Check for form validation error in page before typing/clicking
                        # (e.g. if the email field already has an error message visible from a previous submit)
                        # We will also inspect the page after clicking if it fails, but doing a quick check here is smart
                        if action.get("action", "click") == "type" or value:
                            log_event(f"✍️ Typing value: '{value}'")
                            await locator.fill(str(value))
                        else:
                            log_event("🖱️ Clicking element.")
                            await locator.click()
                        
                        # Wait for page stability or load state to settle down
                        try:
                            if action.get("action", "click") == "click" and not value:
                                await page.wait_for_load_state("load", timeout=2000)
                            else:
                                await page.wait_for_timeout(800)
                        except Exception:
                            pass
                        
                        # Scrape body text to see if duplicate username or invalid password error shows up
                        body_text = await page.locator("body").inner_text()
                        if "already exists" in body_text or "Duplicate" in body_text or "must contain" in body_text:
                            # We got a validation error! Let's trigger the Data Agent
                            log_event("⚠️ DOM indicates a test data constraint/validation error!")
                            
                            # Decide failed fields
                            failed_field = "email" if ("email" in body_text.lower() or "duplicate" in body_text.lower()) else "password"
                            
                            # Ask Data Agent for remediation
                            log_event(f"🧬 Calling Data Generation Agent to remediate `{failed_field}`...")
                            remediation = self.data_agent.generate_remediation_data(
                                test_context=f"Running workflow test case '{test_case_name}'",
                                failed_fields=[failed_field],
                                error_message=body_text[:1000]
                            )
                            
                            new_value = remediation.updated_fields.get(failed_field)
                            if new_value:
                                log_event(f"🧬 Data Agent Remediation Successful! Rationale: {remediation.rationale}")
                                log_event(f"   ↳ New Value: `{new_value}`")
                                
                                # Store in memory
                                self.memory_agent.store_generated_data(
                                    context=f"signup_{failed_field}",
                                    fields={failed_field: new_value},
                                    rationale=remediation.rationale
                                )
                                
                                # Apply regenerated field to the inputs on the page
                                # Look up which selector in actions was used to enter this field
                                target_selector = None
                                for act in actions:
                                    if act.get("value") and (failed_field in act.get("selector", "") or failed_field in act.get("intent", "").lower()):
                                        target_selector = act.get("selector")
                                        break
                                
                                # Fallback selectors
                                if not target_selector:
                                    if failed_field == "email":
                                        target_selector = "input#register-email"
                                    elif failed_field == "password":
                                        target_selector = "input#register-password"
                                
                                if target_selector:
                                    # We need to type the new value into the target field
                                    log_event(f"🧬 Autofilling remediated {failed_field} into `{target_selector}`...")
                                    await page.locator(target_selector).fill(str(new_value))
                                    
                                    # Record in data_regenerations
                                    data_regenerations.append({
                                        "step": step_num,
                                        "field": failed_field,
                                        "old_val": value,
                                        "new_val": new_value,
                                        "rationale": remediation.rationale
                                    })
                                
                                # Refill previous form fields (except the remediated one) to ensure completeness (e.g. password fields)
                                for prev_idx in range(idx):
                                    prev_action = actions[prev_idx]
                                    prev_selector = prev_action.get("selector")
                                    prev_val = prev_action.get("value", "")
                                    if prev_val and prev_selector and prev_selector != target_selector:
                                        try:
                                            prev_locator = page.locator(prev_selector)
                                            if await prev_locator.count() > 0:
                                                log_event(f"🧬 Refilling sibling input `{prev_selector}` to ensure form completeness...")
                                                await prev_locator.fill(str(prev_val))
                                        except Exception:
                                            pass

                                # Re-click/re-execute the current step (which is click submit!)
                                if action.get("action", "click") == "click" and not value:
                                    log_event("🚀 Re-clicking submit button after data remediation...")
                                    await page.locator(current_selector).click()
                                    try:
                                        await page.wait_for_load_state("load", timeout=2000)
                                    except Exception:
                                        await page.wait_for_timeout(1000)
                                    
                                data_fixed = True
                            else:
                                log_event("⚠️ Data Agent did not return a value. Retrying step.")
                                
                        # If execution reaches here, we are done
                        executed = True
                        break

                    except PlaywrightTimeoutError:
                        log_event("💥 Element not found! Attempting self-healing...")
                        # Scrape DOM snippet
                        try:
                            body_html = await page.locator("body").inner_html()
                            dom_snippet = body_html[:40000] # truncate
                        except Exception:
                            dom_snippet = ""
                        
                        log_event("⏳ Calling Self-Healing Recovery Agent...")
                        healing_result = self.recovery_agent.heal_selector(
                            broken_selector=original_selector,
                            intent=intent,
                            dom_snippet=dom_snippet
                        )
                        
                        if healing_result.confidence >= 80:
                            log_event(f"🎯 Recovery Agent proposed selector: `{healing_result.new_selector}` (Confidence: {healing_result.confidence}%)")
                            log_event(f"💡 Rationale: {healing_result.explanation}")
                            
                            # Test the proposed selector
                            try:
                                new_locator = page.locator(healing_result.new_selector)
                                await new_locator.wait_for(state="visible", timeout=3000)
                                if action.get("action", "click") == "type" or value:
                                    await new_locator.fill(str(value))
                                else:
                                    await new_locator.click()
                                    
                                log_event("🚀 Resumed execution successfully with healed selector!")
                                
                                # Wait for stability
                                try:
                                    if action.get("action", "click") == "click" and not value:
                                        await page.wait_for_load_state("load", timeout=2000)
                                    else:
                                        await page.wait_for_timeout(800)
                                except Exception:
                                    pass
                                    
                                # Scrape body text to see if duplicate username or invalid password error shows up
                                body_text = await page.locator("body").inner_text()
                                if "already exists" in body_text or "Duplicate" in body_text or "must contain" in body_text:
                                    log_event("⚠️ DOM indicates a test data constraint/validation error after selector healing!")
                                    
                                    # Decide failed fields
                                    failed_field = "email" if ("email" in body_text.lower() or "duplicate" in body_text.lower()) else "password"
                                    
                                    # Ask Data Agent for remediation
                                    log_event(f"🧬 Calling Data Generation Agent to remediate `{failed_field}`...")
                                    remediation = self.data_agent.generate_remediation_data(
                                        test_context=f"Running workflow test case '{test_case_name}'",
                                        failed_fields=[failed_field],
                                        error_message=body_text[:1000]
                                    )
                                    
                                    new_value = remediation.updated_fields.get(failed_field)
                                    if new_value:
                                        log_event(f"🧬 Data Agent Remediation Successful! Rationale: {remediation.rationale}")
                                        log_event(f"   ↳ New Value: `{new_value}`")
                                        
                                        # Store in memory
                                        self.memory_agent.store_generated_data(
                                            context=f"signup_{failed_field}",
                                            fields={failed_field: new_value},
                                            rationale=remediation.rationale
                                        )
                                        
                                        # Apply regenerated field to the inputs on the page
                                        target_selector = None
                                        for act in actions:
                                            if act.get("value") and (failed_field in act.get("selector", "") or failed_field in act.get("intent", "").lower()):
                                                h_sel = self.memory_agent.lookup_healed_selector(act.get("selector"))
                                                target_selector = h_sel if h_sel else act.get("selector")
                                                break
                                        
                                        if not target_selector:
                                            if failed_field == "email":
                                                target_selector = "input#email-alternative-id" if MOCK_APP_SETTINGS["break_selectors"] else "input#register-email"
                                            elif failed_field == "password":
                                                target_selector = "input#register-password"
                                                
                                        if target_selector:
                                            log_event(f"🧬 Autofilling remediated {failed_field} into `{target_selector}`...")
                                            await page.locator(target_selector).fill(str(new_value))
                                            
                                            # Record in data_regenerations
                                            data_regenerations.append({
                                                "step": step_num,
                                                "field": failed_field,
                                                "old_val": value,
                                                "new_val": new_value,
                                                "rationale": remediation.rationale
                                            })
                                        
                                        # Refill siblings
                                        for prev_idx in range(idx):
                                            prev_action = actions[prev_idx]
                                            h_prev_sel = self.memory_agent.lookup_healed_selector(prev_action.get("selector"))
                                            prev_selector = h_prev_sel if h_prev_sel else prev_action.get("selector")
                                            prev_val = prev_action.get("value", "")
                                            if prev_val and prev_selector and prev_selector != target_selector:
                                                try:
                                                    prev_locator = page.locator(prev_selector)
                                                    if await prev_locator.count() > 0:
                                                        log_event(f"🧬 Refilling sibling input `{prev_selector}` to ensure form completeness...")
                                                        await prev_locator.fill(str(prev_val))
                                                except Exception:
                                                    pass
                                                    
                                        # Re-click/re-execute the current healed step button!
                                        if action.get("action", "click") == "click" and not value:
                                            log_event("🚀 Re-clicking healed submit button after data remediation...")
                                            await page.locator(healing_result.new_selector).click()
                                            try:
                                                await page.wait_for_load_state("load", timeout=2000)
                                            except Exception:
                                                await page.wait_for_timeout(1000)
                                        
                                        data_fixed = True
                                    else:
                                        log_event("⚠️ Data Agent did not return a value. Retrying step.")
                                
                                # Store in memory and update workflow on disk
                                self.memory_agent.store_healing(
                                    broken_selector=original_selector,
                                    intent=intent,
                                    new_selector=healing_result.new_selector,
                                    confidence=healing_result.confidence,
                                    explanation=healing_result.explanation
                                )
                                
                                # Update workflow file actions
                                action["selector"] = healing_result.new_selector
                                save_workflow(workflow)
                                
                                current_selector = healing_result.new_selector
                                healing_applied = True
                                healed_selectors_count += 1
                                healing_detail = {
                                    "broken_selector": original_selector,
                                    "healed_selector": healing_result.new_selector,
                                    "confidence": healing_result.confidence,
                                    "explanation": healing_result.explanation
                                }
                                executed = True
                                break
                            except Exception as e:
                                log_event(f"❌ Proposed selector failed to execute: {e}")
                        else:
                            log_event(f"⚠️ Proposed selector confidence too low ({healing_result.confidence}%). Self-healing aborted.")
                            break
                            
                    except Exception as e:
                        log_event(f"❌ Unexpected step error: {e}")
                        break

                if not executed:
                    overall_status = "FAIL"
                    log_event(f"❌ Step {step_num} Failed. Terminating workflow.")
                    report_steps.append({
                        "step": step_num,
                        "intent": intent,
                        "selector_used": current_selector,
                        "status": "FAIL",
                        "error": "Selector could not be resolved or action failed.",
                        "healed": False
                    })
                    break
                else:
                    report_steps.append({
                        "step": step_num,
                        "intent": intent,
                        "selector_used": current_selector,
                        "status": "SUCCESS",
                        "healed": healing_applied,
                        "healed_details": healing_detail,
                        "data_remediated": data_fixed,
                        "value_used": value
                    })

                    # Check for Level 2 rules on current page state
                    if rules:
                        for rule in rules:
                            rule_name = rule.get("name")
                            variables_def = rule.get("variables", {})
                            all_present = True
                            for var_name, selector in variables_def.items():
                                try:
                                    if await page.locator(selector).count() == 0:
                                        all_present = False
                                        break
                                except Exception:
                                    all_present = False
                                    break
                            
                            if all_present:
                                rule_report = await self.validator.validate_level2(page, [rule])
                                if rule_report["results"]:
                                    res = rule_report["results"][0]
                                    # If we haven't evaluated this rule yet, or if this run got a PASS, save it!
                                    if rule_name not in level2_results or res["status"] == "PASS":
                                        level2_results[rule_name] = res

            # Capture page screenshot before close
            try:
                await page.screenshot(path=screenshot_path)
                log_event(f"📸 Captured final screenshot to {screenshot_path}")
            except Exception as e:
                log_event(f"⚠️ Failed to capture screenshot: {e}")
                web_screenshot_path = None

            # Run levels of validation if we completed or reached the end
            log_event("🏁 Running Validation Engine...")
            level1 = await self.validator.validate_level1(page)
            
            # Level 2 Business checks compilation
            level2_status = "PASS"
            level2_list = list(level2_results.values())
            
            if rules:
                # If any rule is missing from level2_results, try to run it on final page
                for rule in rules:
                    rule_name = rule.get("name")
                    if rule_name not in level2_results:
                        rule_report = await self.validator.validate_level2(page, [rule])
                        if rule_report["results"]:
                            level2_results[rule_name] = rule_report["results"][0]
                
                level2_list = list(level2_results.values())
                if any(r["status"] == "FAIL" for r in level2_list) or not level2_list:
                    level2_status = "FAIL"
            
            level2 = {
                "status": level2_status,
                "results": level2_list
            }
            
            # Level 3 Semantic check
            level3 = {"status": "PASS", "explanation": "No requirements provided"}
            if requirement_desc:
                level3 = await self.validator.validate_level3(page, requirement_desc, workflow.get("context", "Validating cart operations"))

            # Determine final status
            if overall_status == "PASS":
                if level1["status"] == "FAIL" or level2["status"] == "FAIL" or level3["status"] == "FAIL":
                    overall_status = "FAIL"
                elif healed_selectors_count > 0:
                    overall_status = "HEALED"
            
            # Prepare Report
            report = {
                "id": f"run_{int(datetime.now().timestamp())}",
                "workflow_name": test_case_name,
                "timestamp": datetime.now().isoformat(),
                "status": overall_status,
                "steps": report_steps,
                "logs": logs,
                "healed_selectors_count": healed_selectors_count,
                "data_regenerations": data_regenerations,
                "screenshot": web_screenshot_path,
                "validation": {
                    "level1": level1,
                    "level2": level2,
                    "level3": level3
                }
            }
            
            # Save report to DB
            save_report(report)
            log_event(f"📊 Test report saved. Overall Status: {overall_status}")
            
            await browser.close()
            return report

if __name__ == "__main__":
    # Standard dummy run
    import sys
    from database.db_utils import get_workflows
    
    async def main():
        orchestrator = UnifiedTestOrchestrator()
        wfs = get_workflows()
        if wfs:
            print(f"Running first workflow: {wfs[0]['test_case_name']}")
            await orchestrator.run_live_workflow(wfs[0])
        else:
            print("No workflows found in database to run.")
            
    asyncio.run(main())