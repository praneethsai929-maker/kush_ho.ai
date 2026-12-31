import os
import sys
import time
import asyncio
import threading
import requests
import uvicorn

# Ensure project root is in the path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.db_utils import save_workflow, save_requirements, get_reports, get_memory
from orchestrator import UnifiedTestOrchestrator

PORT = 8000
BASE_URL = f"http://localhost:{PORT}"

def start_server():
    print("🚀 Starting FastAPI backend server in test thread...")
    uvicorn.run("api.main:app", host="127.0.0.1", port=PORT, log_level="warning")

async def run_e2e_scenarios():
    print("\n==================================================")
    print("🧪 STARTING INTEGRATED E2E TEST SUITE FOR KUSHOQA")
    print("==================================================\n")
    
    # Clear database and initialize clean db structure
    from database.db_utils import save_db
    save_db({
        "workflows": [],
        "requirements": {
            "raw_text": "",
            "rules": []
        },
        "reports": [],
        "memory": {
            "healed_selectors": {},
            "generated_data": []
        }
    })
    print("🧹 Cleared database/db.json.")
    
    # 1. Initialize Baseline 8-Step Workflow
    baseline_workflow = {
        "test_case_name": "e2e_purchase_validation_test",
        "starting_url": f"{BASE_URL}/mock-app",
        "context": "Demonstrates user registration, product searching, coupon entry, and checkout validation.",
        "actions": [
            {
                "step": 0,
                "value": "coder_praneeth@company.com",
                "intent": "Enter registration email address",
                "selector": "input#register-email"
            },
            {
                "step": 1,
                "value": "secret123",
                "intent": "Enter account password",
                "selector": "input#register-password"
            },
            {
                "step": 2,
                "value": "",
                "intent": "Submit the registration form",
                "selector": "button.btn-submit-main"
            },
            {
                "step": 3,
                "value": "Artificial Intelligence",
                "intent": "Enter query in search input",
                "selector": "input#search-box"
            },
            {
                "step": 4,
                "value": "",
                "intent": "Click search submit button",
                "selector": "button.search-btn"
            },
            {
                "step": 5,
                "value": "SAVE50",
                "intent": "Enter coupon promo code",
                "selector": "input#coupon-code"
            },
            {
                "step": 6,
                "value": "",
                "intent": "Click Apply coupon button",
                "selector": "button.coupon-btn"
            },
            {
                "step": 7,
                "value": "",
                "intent": "Proceed to checkout and complete purchase",
                "selector": "a#checkout-btn"
            }
        ]
    }
    save_workflow(baseline_workflow)
    print("💾 Baseline test workflow saved to database.")

    # 2. Parse Requirements using Gemini Agent
    requirements_text = (
        "- Coupon reduces price: discounted price must be strictly less than original price\n"
        "- Shipping is free when subtotal is greater than $100, otherwise shipping is $10\n"
        "- Total is equal to subtotal plus tax plus shipping"
    )
    print("🧠 Invoking Gemini to parse business rules...")
    try:
        res = requests.post(
            f"{BASE_URL}/api/requirements/parse",
            json={"raw_text": requirements_text}
        )
        parsed_data = res.json()
        print(f"✅ Rules Parsed: {len(parsed_data.get('rules', []))} active rules stored.")
    except Exception as e:
        print(f"❌ Failed parsing requirements: {e}")
        return

    orchestrator = UnifiedTestOrchestrator()

    # Pre-register email to guarantee duplicate trigger
    print("👤 Pre-registering 'coder_praneeth@company.com' to guarantee database duplicate constraint...")
    try:
        requests.post(f"{BASE_URL}/mock-app/register", data={
            "email": "coder_praneeth@company.com",
            "password": "initial_password"
        })
    except Exception as e:
        print(f"⚠️ Warning: Pre-registration failed: {e}")

    # -------------------------------------------------------------------------
    # TEST 1: Unique Test Data Generation (Stage 6)
    # -------------------------------------------------------------------------
    print("\n--- TEST 1: Standard Execution & Unique Data Remediation ---")
    # Reset mock settings
    requests.post(f"{BASE_URL}/api/mock-app/settings", json={
        "break_selectors": False,
        "scam_coupon": False,
        "redirect_loop": False
    })
    
    report1 = await orchestrator.run_live_workflow(
        workflow=baseline_workflow,
        requirement_desc="The user must successfully complete the purchase checkout and reach the order confirmation page. The system must not show any server errors or redirect loops back to the cart or signup page.",
        rules=parsed_data.get("rules", [])
    )
    
    print(f"Result Status: {report1['status']}")
    assert report1["status"] in ["PASS", "HEALED"], "Test 1 failed to pass."
    assert len(report1["data_regenerations"]) > 0, "Test 1 did not trigger email regeneration."
    print("✅ TEST 1 PASSED: Data Agent caught duplicate error and successfully generated a unique email.")
    
    # -------------------------------------------------------------------------
    # TEST 2: Selector Self-Healing (Stage 7)
    # -------------------------------------------------------------------------
    print("\n--- TEST 2: Selector Mutation and Self-Healing ---")
    # Enable Break Selectors
    requests.post(f"{BASE_URL}/api/mock-app/settings", json={
        "break_selectors": True,
        "scam_coupon": False,
        "redirect_loop": False
    })
    
    # Run the test again - it will hit broken selectors on Step 0, Step 2, Step 3, and Step 7
    # Note: Because the Data Agent cached the correct unique email in MemoryAgent in Test 1,
    # the orchestrator might use the latest unique email or run duplicate check again. Either is fine.
    report2 = await orchestrator.run_live_workflow(
        workflow=baseline_workflow,
        requirement_desc="The user must successfully complete the purchase checkout and reach the order confirmation page. The system must not show any server errors or redirect loops back to the cart or signup page.",
        rules=parsed_data.get("rules", [])
    )
    
    print(f"Result Status: {report2['status']}")
    assert report2["status"] in ["PASS", "HEALED"], "Test 2 failed to heal and pass."
    assert report2["healed_selectors_count"] > 0, "Test 2 did not trigger selector healing."
    
    # Verify memory contains healed items
    mem = get_memory()
    healed_sels = mem.get("healed_selectors", {})
    assert len(healed_sels) > 0, "Healed selectors not recorded in memory."
    print("✅ TEST 2 PASSED: Orchestrator successfully healed mutated selectors and recorded updates.")

    # -------------------------------------------------------------------------
    # TEST 3: Level 2 and Level 3 Business Rule Violations (Stage 9)
    # -------------------------------------------------------------------------
    print("\n--- TEST 3: Business Validation & Semantic Violations ---")
    # Enable Scam Coupon and Redirect Loop settings, but disable Break Selectors to run standard flow
    requests.post(f"{BASE_URL}/api/mock-app/settings", json={
        "break_selectors": False,
        "scam_coupon": True,
        "redirect_loop": True
    })
    
    # Create workflow that uses the 'SCAM' coupon in Step 5
    violating_workflow = baseline_workflow.copy()
    violating_workflow["actions"] = [
        {
            "step": 0,
            "value": "coder_praneeth@company.com",
            "intent": "Enter registration email address",
            "selector": "input#register-email"
        },
        {
            "step": 1,
            "value": "secret123",
            "intent": "Enter account password",
            "selector": "input#register-password"
        },
        {
            "step": 2,
            "value": "",
            "intent": "Submit the registration form",
            "selector": "button.btn-submit-main"
        },
        {
            "step": 3,
            "value": "Artificial Intelligence",
            "intent": "Enter query in search input",
            "selector": "input#search-box"
        },
        {
            "step": 4,
            "value": "",
            "intent": "Click search submit button",
            "selector": "button.search-btn"
        },
        {
            "step": 5,
            "value": "SCAM",
            "intent": "Enter coupon promo code",
            "selector": "input#coupon-code"
        },
        {
            "step": 6,
            "value": "",
            "intent": "Click Apply coupon button",
            "selector": "button.coupon-btn"
        },
        {
            "step": 7,
            "value": "",
            "intent": "Proceed to checkout and complete purchase",
            "selector": "a#checkout-btn"
        }
    ]
    
    report3 = await orchestrator.run_live_workflow(
        workflow=violating_workflow,
        requirement_desc="The user must successfully complete the purchase checkout and reach the order confirmation page. The system must not show any server errors or redirect loops back to the cart or signup page.",
        rules=parsed_data.get("rules", [])
    )
    
    print(f"Result Status: {report3['status']}")
    # Assert Level 2 fail (SCAM coupon increases price)
    lvl2_status = report3["validation"]["level2"]["status"]
    print(f"Level 2 Business Validation Status: {lvl2_status}")
    assert lvl2_status == "FAIL", "Level 2 check did not catch scam coupon violation."
    
    # Assert Level 3 fail (Redirect loop redirects back to home/signup instead of payment success)
    lvl3_status = report3["validation"]["level3"]["status"]
    print(f"Level 3 Semantic Validation Status: {lvl3_status}")
    print(f"Level 3 Reasoning: {report3['validation']['level3']['explanation']}")
    assert lvl3_status == "FAIL", "Level 3 check did not catch redirect semantic violation."
    
    assert report3["status"] == "FAIL", "Workflow did not return final FAIL status."
    print("✅ TEST 3 PASSED: Validation Engine correctly flagged Level 2 calculations and Level 3 semantic loop failures.")
    
    print("\n==================================================")
    print("🎉 ALL INTEGRATION E2E TEST SCENARIOS COMPLETED SUCCESSFULLY!")
    print("==================================================\n")

if __name__ == "__main__":
    # Start FastAPI in thread
    t = threading.Thread(target=start_server, daemon=True)
    t.start()
    
    # Give uvicorn a second to bind
    time.sleep(2.5)
    
    try:
        asyncio.run(run_e2e_scenarios())
    except KeyboardInterrupt:
        print("Test run interrupted.")
    except AssertionError as ae:
        print(f"❌ TEST SUITE FAILURE: {ae}")
        sys.exit(1)
    except Exception as e:
        print(f"❌ TEST SUITE CRASHED: {e}")
        sys.exit(1)
        
    print("🏁 Tests completed. Exiting.")
    sys.exit(0)
