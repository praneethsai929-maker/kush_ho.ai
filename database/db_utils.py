import os
import json
from typing import Dict, Any, List

DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "db.json")

def get_db() -> Dict[str, Any]:
    if not os.path.exists(DB_PATH):
        # Create default
        default_db = {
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
        }
        save_db(default_db)
        return default_db
    
    try:
        with open(DB_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        # Fallback if corrupted
        return {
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
        }

def save_db(data: Dict[str, Any]):
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    with open(DB_PATH, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)

def get_workflows() -> List[Dict[str, Any]]:
    return get_db().get("workflows", [])

def save_workflow(workflow: Dict[str, Any]):
    db = get_db()
    workflows = db.get("workflows", [])
    # Check if exists
    name = workflow.get("test_case_name")
    for i, wf in enumerate(workflows):
        if wf.get("test_case_name") == name:
            workflows[i] = workflow
            break
    else:
        workflows.append(workflow)
    db["workflows"] = workflows
    save_db(db)

def get_requirements() -> Dict[str, Any]:
    return get_db().get("requirements", {"raw_text": "", "rules": []})

def save_requirements(raw_text: str, rules: List[Dict[str, Any]]):
    db = get_db()
    db["requirements"] = {
        "raw_text": raw_text,
        "rules": rules
    }
    save_db(db)

def get_reports() -> List[Dict[str, Any]]:
    return get_db().get("reports", [])

def save_report(report: Dict[str, Any]):
    db = get_db()
    reports = db.get("reports", [])
    reports.append(report)
    db["reports"] = reports
    save_db(db)

def get_memory() -> Dict[str, Any]:
    return get_db().get("memory", {"healed_selectors": {}, "generated_data": []})

def add_healed_selector(broken_selector: str, intent: str, new_selector: str, confidence: int, explanation: str):
    db = get_db()
    memory = db.get("memory", {"healed_selectors": {}, "generated_data": []})
    
    # Store by both broken selector and intent for high-confidence recall
    memory["healed_selectors"][broken_selector] = {
        "new_selector": new_selector,
        "intent": intent,
        "confidence": confidence,
        "explanation": explanation
    }
    db["memory"] = memory
    save_db(db)

def add_generated_data(context: str, fields: Dict[str, Any], rationale: str):
    db = get_db()
    memory = db.get("memory", {"healed_selectors": {}, "generated_data": []})
    
    memory["generated_data"].append({
        "context": context,
        "fields": fields,
        "rationale": rationale
    })
    db["memory"] = memory
    save_db(db)
