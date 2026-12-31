import os
import sys
import uuid
import asyncio
import threading
from datetime import datetime
from typing import Dict, Any, Optional
from fastapi import FastAPI, BackgroundTasks, HTTPException, Form
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# Ensure project root is in the path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.db_utils import get_workflows, save_workflow, get_requirements, save_requirements, get_reports, get_memory, save_report
from agents.requirement_agent import RequirementAgent
from orchestrator import UnifiedTestOrchestrator

app = FastAPI(title="Adaptive AI UI Testing Platform API")

# Global configurations & state
MOCK_APP_SETTINGS = {
    "break_selectors": False,
    "scam_coupon": False,
    "redirect_loop": False
}

ACTIVE_RUNS: Dict[str, Dict[str, Any]] = {}

# Ensure static directories exist
os.makedirs("ui", exist_ok=True)
os.makedirs(os.path.join("ui", "screenshots"), exist_ok=True)

# ----------------- FastAPI Models -----------------
class RecordRequest(BaseModel):
    test_case_name: str
    starting_url: str

class ExecuteRequest(BaseModel):
    test_case_name: str

class RequirementsRequest(BaseModel):
    raw_text: str

class MockSettingsRequest(BaseModel):
    break_selectors: bool
    scam_coupon: bool
    redirect_loop: bool

# ----------------- Background Execution Workers -----------------
def record_worker(test_case_name: str, url: str):
    try:
        from recorder.action_recorder import ActionRecorder
        recorder = ActionRecorder(test_case_name)
        recorder.start_recording(url)
    except Exception as e:
        print(f"❌ Error in recording worker: {e}")

def run_test_worker(run_id: str, workflow: dict, requirement_desc: str, rules: list):
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    
    def log_callback(msg: str):
        if run_id in ACTIVE_RUNS:
            ACTIVE_RUNS[run_id]["logs"].append(msg)
            
    try:
        orchestrator = UnifiedTestOrchestrator()
        # Run live workflow synchronously in this background thread loop
        report = loop.run_until_complete(
            orchestrator.run_live_workflow(
                workflow=workflow,
                requirement_desc=requirement_desc,
                rules=rules,
                log_callback=log_callback
            )
        )
        if run_id in ACTIVE_RUNS:
            ACTIVE_RUNS[run_id]["status"] = "completed"
            ACTIVE_RUNS[run_id]["report"] = report
    except Exception as e:
        error_msg = f"❌ Execution crashed: {str(e)}"
        print(error_msg)
        if run_id in ACTIVE_RUNS:
            ACTIVE_RUNS[run_id]["status"] = "failed"
            ACTIVE_RUNS[run_id]["logs"].append(error_msg)
            # Create a mock report for visual failure mapping
            failed_report = {
                "id": run_id,
                "workflow_name": workflow.get("test_case_name", "Unknown"),
                "timestamp": datetime.now().isoformat(),
                "status": "FAIL",
                "steps": [],
                "logs": ACTIVE_RUNS[run_id]["logs"],
                "healed_selectors_count": 0,
                "data_regenerations": [],
                "screenshot": None,
                "validation": {
                    "level1": {"status": "FAIL", "errors": [str(e)]},
                    "level2": {"status": "FAIL", "results": []},
                    "level3": {"status": "FAIL", "explanation": f"Crash: {str(e)}"}
                }
            }
            ACTIVE_RUNS[run_id]["report"] = failed_report
            save_report(failed_report)
    finally:
        loop.close()

# ----------------- API Endpoints -----------------
@app.get("/api/workflows")
def list_workflows():
    return get_workflows()

@app.post("/api/workflows/save")
def save_wf(workflow: dict):
    save_workflow(workflow)
    return {"status": "success"}

@app.post("/api/record")
def trigger_record(req: RecordRequest):
    # Spin up recorder in a background thread since it runs Chromium UI
    t = threading.Thread(target=record_worker, args=(req.test_case_name, req.starting_url))
    t.daemon = True
    t.start()
    return {"status": "recording_started", "message": "Playwright window launching on desktop."}

@app.post("/api/requirements/parse")
def parse_reqs(req: RequirementsRequest):
    try:
        agent = RequirementAgent()
        parsed = agent.parse_requirements(req.raw_text)
        # Convert rules to clean dict format
        rules_list = [r.model_dump() for r in parsed.rules]
        save_requirements(req.raw_text, rules_list)
        return {
            "status": "success",
            "rationale": parsed.rationale,
            "rules": rules_list
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Requirements parsing failed: {str(e)}")

@app.get("/api/requirements")
def fetch_reqs():
    return get_requirements()

@app.post("/api/execute")
def trigger_execute(req: ExecuteRequest):
    workflows = get_workflows()
    target_wf = None
    for wf in workflows:
        if wf.get("test_case_name") == req.test_case_name:
            target_wf = wf
            break
            
    if not target_wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
        
    reqs_db = get_requirements()
    requirement_desc = reqs_db.get("raw_text", "")
    rules = reqs_db.get("rules", [])
    
    run_id = f"run_{str(uuid.uuid4())[:8]}"
    ACTIVE_RUNS[run_id] = {
        "status": "running",
        "logs": ["🤖 Initializing Live Execution Orchestration..."],
        "report": None
    }
    
    # Run test execution in background thread
    t = threading.Thread(target=run_test_worker, args=(run_id, target_wf, requirement_desc, rules))
    t.daemon = True
    t.start()
    
    return {"run_id": run_id, "status": "running"}

@app.get("/api/active-run/{run_id}")
def get_active_run(run_id: str):
    if run_id not in ACTIVE_RUNS:
        raise HTTPException(status_code=404, detail="Run ID not found")
    return ACTIVE_RUNS[run_id]

@app.get("/api/reports")
def list_reports():
    return get_reports()

@app.get("/api/memory")
def get_memory_log():
    return get_memory()

@app.post("/api/mock-app/settings")
def update_mock_settings(settings: MockSettingsRequest):
    global MOCK_APP_SETTINGS
    MOCK_APP_SETTINGS["break_selectors"] = settings.break_selectors
    MOCK_APP_SETTINGS["scam_coupon"] = settings.scam_coupon
    MOCK_APP_SETTINGS["redirect_loop"] = settings.redirect_loop
    return MOCK_APP_SETTINGS

@app.get("/api/mock-app/settings")
def get_mock_settings():
    return MOCK_APP_SETTINGS

# ----------------- Mock Application Pages -----------------
@app.get("/mock-app", response_class=HTMLResponse)
def mock_app_index():
    # Registration Flow Page
    email_id = "email-alternative-id" if MOCK_APP_SETTINGS["break_selectors"] else "register-email"
    btn_class = "btn-submit-alternative" if MOCK_APP_SETTINGS["break_selectors"] else "btn-submit-main"
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock E-Commerce - Registration</title>
        <style>
            body {{
                font-family: 'Outfit', sans-serif;
                background-color: #0d1117;
                color: #c9d1d9;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                height: 100vh;
                margin: 0;
            }}
            .card {{
                background-color: #161b22;
                border: 1px border #30363d;
                padding: 40px;
                border-radius: 12px;
                box-shadow: 0 4px 20px rgba(0,0,0,0.3);
                width: 380px;
            }}
            h2 {{ color: #58a6ff; margin-bottom: 20px; text-align: center; }}
            label {{ display: block; margin-top: 15px; margin-bottom: 5px; font-weight: 500; font-size: 14px; }}
            input {{
                width: 100%;
                padding: 10px;
                border-radius: 6px;
                border: 1px solid #30363d;
                background-color: #0d1117;
                color: #c9d1d9;
                box-sizing: border-box;
                font-size: 15px;
            }}
            input:focus {{ outline: none; border-color: #58a6ff; }}
            .btn {{
                width: 100%;
                padding: 12px;
                border-radius: 6px;
                border: none;
                margin-top: 25px;
                cursor: pointer;
                font-weight: 600;
                font-size: 15px;
            }}
            .btn-submit-main {{ background-color: #238636; color: white; }}
            .btn-submit-main:hover {{ background-color: #2ea043; }}
            .btn-submit-alternative {{ background-color: #8957e5; color: white; }}
            .btn-submit-alternative:hover {{ background-color: #a371f7; }}
            .error {{ color: #f85149; margin-top: 15px; font-size: 14px; text-align: center; font-weight: 500; }}
            .settings-indicator {{
                margin-top: 20px;
                font-size: 12px;
                color: #8b949e;
                text-align: center;
            }}
        </style>
    </head>
    <body>
        <div class="card">
            <h2>Mock E-Commerce Account</h2>
            <form action="/mock-app/register" method="POST">
                <label for="{email_id}">Email Address</label>
                <input type="text" id="{email_id}" name="email" placeholder="you@company.com" required>
                
                <label for="register-password">Password</label>
                <input type="password" id="register-password" name="password" placeholder="••••••••" required>
                
                <button type="submit" class="btn {btn_class}">Create QA Test Account</button>
            </form>
            <div class="settings-indicator">
                UI Mutation: {"ON (Broken ID/Class active)" if MOCK_APP_SETTINGS["break_selectors"] else "OFF"}
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)

@app.post("/mock-app/register")
def mock_app_register_submit(email: str = Form(""), password: str = Form("")):
    # If duplicate email, return error html
    if email.strip() == "coder_praneeth@company.com":
        email_id = "email-alternative-id" if MOCK_APP_SETTINGS["break_selectors"] else "register-email"
        btn_class = "btn-submit-alternative" if MOCK_APP_SETTINGS["break_selectors"] else "btn-submit-main"
        
        html = f"""
        <!DOCTYPE html>
        <html>
        <head>
            <title>Mock E-Commerce - Registration Error</title>
            <style>
                body {{
                    font-family: 'Outfit', sans-serif;
                    background-color: #0d1117;
                    color: #c9d1d9;
                    display: flex;
                    align-items: center;
                    justify-content: center;
                    height: 100vh;
                    margin: 0;
                }}
                .card {{
                    background-color: #161b22;
                    border: 1px solid #30363d;
                    padding: 40px;
                    border-radius: 12px;
                    box-shadow: 0 4px 20px rgba(0,0,0,0.3);
                    width: 380px;
                }}
                h2 {{ color: #58a6ff; margin-bottom: 20px; text-align: center; }}
                label {{ display: block; margin-top: 15px; margin-bottom: 5px; font-weight: 500; }}
                input {{
                    width: 100%;
                    padding: 10px;
                    border-radius: 6px;
                    border: 1px solid #30363d;
                    background-color: #0d1117;
                    color: #c9d1d9;
                    box-sizing: border-box;
                    font-size: 15px;
                }}
                .btn {{
                    width: 100%;
                    padding: 12px;
                    border-radius: 6px;
                    border: none;
                    margin-top: 25px;
                    cursor: pointer;
                    font-weight: 600;
                    font-size: 15px;
                }}
                .btn-submit-main {{ background-color: #238636; color: white; }}
                .btn-submit-alternative {{ background-color: #8957e5; color: white; }}
                .error {{ color: #f85149; margin-top: 15px; font-size: 14px; text-align: center; font-weight: bold; }}
            </style>
        </head>
        <body>
            <div class="card">
                <h2>Mock E-Commerce Account</h2>
                <form action="/mock-app/register" method="POST">
                    <label for="{email_id}">Email Address</label>
                    <input type="text" id="{email_id}" name="email" value="{email}" placeholder="you@company.com" required>
                    
                    <label for="register-password">Password</label>
                    <input type="password" id="register-password" name="password" placeholder="••••••••" required>
                    
                    <button type="submit" class="btn {btn_class}">Create QA Test Account</button>
                </form>
                <div class="error" id="error-message">SQLSTATE[23000]: Duplicate entry '{email}' for key 'users_email_unique'</div>
            </div>
        </body>
        </html>
        """
        return HTMLResponse(content=html)
        
    return RedirectResponse(url="/mock-app/cart", status_code=303)

@app.get("/mock-app/cart", response_class=HTMLResponse)
def mock_app_cart(coupon: str = ""):
    # E-commerce cart page
    search_id = "query-input" if MOCK_APP_SETTINGS["break_selectors"] else "search-box"
    checkout_id = "pay-now-btn" if MOCK_APP_SETTINGS["break_selectors"] else "checkout-btn"
    
    # Calculate prices
    original_price = 150.00
    discount = 0.00
    
    # Process Coupon
    coupon_applied = False
    coupon_error = False
    if coupon == "SAVE50":
        discount = 50.00
        coupon_applied = True
    elif coupon == "SCAM":
        # Business logic failure: scam coupon INCREASES price!
        if MOCK_APP_SETTINGS["scam_coupon"]:
            discount = -50.00 # Add $50 instead of subtracting!
            coupon_applied = True
        else:
            coupon_error = True
    elif coupon:
        coupon_error = True
        
    discounted_price = original_price - discount
    subtotal = discounted_price
    
    # Shipping logic: free over $100
    shipping = 10.00
    if subtotal > 100.00:
        shipping = 0.00
        
    tax = subtotal * 0.08
    total = subtotal + tax + shipping
    
    html = f"""
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock E-Commerce - Checkout</title>
        <style>
            body {{
                font-family: 'Outfit', sans-serif;
                background-color: #0d1117;
                color: #c9d1d9;
                margin: 0;
                padding: 40px;
                display: flex;
                justify-content: center;
            }}
            .container {{
                display: flex;
                gap: 40px;
                width: 900px;
            }}
            .main-content {{
                flex: 2;
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 12px;
                padding: 30px;
            }}
            .sidebar {{
                flex: 1;
                background-color: #161b22;
                border: 1px solid #30363d;
                border-radius: 12px;
                padding: 30px;
                height: fit-content;
            }}
            h2, h3 {{ color: #58a6ff; margin-top: 0; }}
            .search-section {{
                margin-bottom: 25px;
                padding-bottom: 20px;
                border-bottom: 1px solid #30363d;
            }}
            .search-box-container {{
                display: flex;
                gap: 10px;
            }}
            .search-input {{
                flex: 1;
                padding: 8px;
                background-color: #0d1117;
                border: 1px solid #30363d;
                border-radius: 6px;
                color: white;
            }}
            .search-btn {{
                padding: 8px 15px;
                background-color: #58a6ff;
                border: none;
                border-radius: 6px;
                color: #0d1117;
                font-weight: bold;
                cursor: pointer;
            }}
            .item-row {{
                display: flex;
                justify-content: space-between;
                margin: 15px 0;
            }}
            .price-val {{ font-weight: bold; }}
            .coupon-container {{
                margin-top: 25px;
                padding-top: 20px;
                border-top: 1px solid #30363d;
            }}
            .coupon-input-group {{
                display: flex;
                gap: 10px;
                margin-top: 10px;
            }}
            .coupon-input {{
                flex: 1;
                padding: 8px;
                background-color: #0d1117;
                border: 1px solid #30363d;
                border-radius: 6px;
                color: white;
            }}
            .coupon-btn {{
                padding: 8px 15px;
                background-color: #30363d;
                border: none;
                border-radius: 6px;
                color: #c9d1d9;
                font-weight: bold;
                cursor: pointer;
            }}
            .detail-row {{
                display: flex;
                justify-content: space-between;
                margin: 10px 0;
                font-size: 14px;
            }}
            .total-row {{
                display: flex;
                justify-content: space-between;
                margin-top: 15px;
                padding-top: 15px;
                border-top: 1px solid #30363d;
                font-size: 18px;
                font-weight: bold;
                color: #58a6ff;
            }}
            .checkout-btn {{
                display: block;
                width: 100%;
                text-align: center;
                padding: 12px;
                background-color: #238636;
                color: white;
                border-radius: 6px;
                font-weight: bold;
                text-decoration: none;
                margin-top: 20px;
            }}
            .pay-now-btn {{
                display: block;
                width: 100%;
                text-align: center;
                padding: 12px;
                background-color: #8957e5;
                color: white;
                border-radius: 6px;
                font-weight: bold;
                text-decoration: none;
                margin-top: 20px;
            }}
            .success-msg {{ color: #3fb950; font-size: 14px; margin-top: 5px; }}
            .error-msg {{ color: #f85149; font-size: 14px; margin-top: 5px; }}
        </style>
    </head>
    <body>
        <div class="container">
            <div class="main-content">
                <div class="search-section">
                    <h3>Explore Shopping</h3>
                    <div class="search-box-container">
                        <input type="text" id="{search_id}" class="search-input" placeholder="Search item...">
                        <button class="search-btn">Search</button>
                    </div>
                </div>
                <h3>Your Cart Items</h3>
                <div class="item-row">
                    <span>Premium AI Test Suite License (1x)</span>
                    <span class="price-val">$150.00</span>
                </div>
                
                <div class="coupon-container">
                    <h3>Apply Promo Coupon</h3>
                    <form action="/mock-app/cart" method="GET">
                        <div class="coupon-input-group">
                            <input type="text" id="coupon-code" name="coupon" class="coupon-input" value="{coupon}" placeholder="Enter SAVE50">
                            <button type="submit" class="coupon-btn">Apply</button>
                        </div>
                    </form>
                    {f'<div class="success-msg">Promo applied!</div>' if coupon_applied and discount > 0 else ''}
                    {f'<div class="error-msg">Business Alert: Coupon applied but price went UP!</div>' if coupon_applied and discount < 0 else ''}
                    {f'<div class="error-msg">Invalid coupon code.</div>' if coupon_error else ''}
                </div>
            </div>
            
            <div class="sidebar">
                <h3>Order Calculations</h3>
                
                <div class="detail-row">
                    <span>Original Price</span>
                    <span class="original-price">${original_price:.2f}</span>
                </div>
                
                <div class="detail-row">
                    <span>Discounted Price</span>
                    <span class="discounted-price">${discounted_price:.2f}</span>
                </div>
                
                <div class="detail-row">
                    <span>Subtotal</span>
                    <span class="subtotal-val">${subtotal:.2f}</span>
                </div>
                
                <div class="detail-row">
                    <span>Sales Tax (8%)</span>
                    <span class="tax-val">${tax:.2f}</span>
                </div>
                
                <div class="detail-row">
                    <span>Shipping Fee</span>
                    <span class="shipping-val">${shipping:.2f}</span>
                </div>
                
                <div class="total-row">
                    <span>Total Bill</span>
                    <span class="total-val">${total:.2f}</span>
                </div>
                
                <a href="/mock-app/checkout-redirect" id="{checkout_id}" class="{checkout_id}">Proceed to Checkout</a>
            </div>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)

@app.get("/mock-app/checkout-redirect")
def mock_app_checkout_redirect():
    if MOCK_APP_SETTINGS["redirect_loop"]:
        # Semantic failure! Redirects back to cart or registration page instead of success page
        return RedirectResponse(url="/mock-app", status_code=302)
    return RedirectResponse(url="/mock-app/payment-success", status_code=302)

@app.get("/mock-app/payment-success", response_class=HTMLResponse)
def mock_app_payment_success():
    html = """
    <!DOCTYPE html>
    <html>
    <head>
        <title>Mock E-Commerce - Order Confirmed</title>
        <style>
            body {
                font-family: 'Outfit', sans-serif;
                background-color: #0d1117;
                color: #c9d1d9;
                display: flex;
                flex-direction: column;
                align-items: center;
                justify-content: center;
                height: 100vh;
                margin: 0;
            }
            .card {
                background-color: #161b22;
                border: 1px solid #30363d;
                padding: 40px;
                border-radius: 12px;
                box-shadow: 0 4px 20px rgba(0,0,0,0.3);
                text-align: center;
                width: 450px;
            }
            h1 { color: #3fb950; margin-bottom: 20px; }
            p { font-size: 16px; color: #8b949e; line-height: 1.6; }
            .home-btn {
                display: inline-block;
                padding: 10px 20px;
                background-color: #21262d;
                border: 1px solid #30363d;
                border-radius: 6px;
                color: #c9d1d9;
                text-decoration: none;
                margin-top: 25px;
                font-weight: bold;
            }
            .home-btn:hover { background-color: #30363d; }
        </style>
    </head>
    <body>
        <div class="card">
            <h1>Order Confirmation</h1>
            <p>Your order is complete. Payment Successful! Thank you for your purchase.</p>
            <a href="/mock-app" class="home-btn">Return to Portal</a>
        </div>
    </body>
    </html>
    """
    return HTMLResponse(content=html)

# Mount Dashboard frontend code
# FastAPI will serve static assets from ui folder
# We serve index.html at root
app.mount("/screenshots", StaticFiles(directory=os.path.join("ui", "screenshots")), name="screenshots")
app.mount("/", StaticFiles(directory="ui", html=True), name="ui")

if __name__ == "__main__":
    import uvicorn
    print("🚀 Starting FastAPI backend server on http://localhost:8000...")
    uvicorn.run("api.main:app", host="127.0.0.1", port=8000, reload=True)
