import json
import os
import sys
from playwright.sync_api import sync_playwright

# Ensure project root is in the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agents.intent_extractor import IntentExtractor
from database.db_utils import save_workflow

class ActionRecorder:
    def __init__(self, test_name):
        self.test_name = test_name
        self.recorded_actions = []
        os.makedirs("recordings", exist_ok=True)
        self.filename = os.path.join("recordings", f"{test_name}.json")

    def handle_recorded_action(self, action_data):
        print(f"Recorded Raw Action: {action_data}")
        self.recorded_actions.append(action_data)

    def start_recording(self, url):
        with sync_playwright() as p:
            # Headless must be False so the user can interact on screen!
            browser = p.chromium.launch(headless=False)
            context = browser.new_context(viewport={"width": 1280, "height": 800})
            page = context.new_page()

            page.expose_function("recordAction", self.handle_recorded_action)

            # Injected script to capture Click and Change/Type actions
            js_listener_script = """
            document.addEventListener('click', (e) => {
                let element = e.target;
                let tag = element.tagName.toLowerCase();
                let typeStr = element.type ? `[type="${element.type}"]` : '';
                let idStr = element.id ? `#${element.id}` : '';
                let classStr = element.className && typeof element.className === 'string' ? `.${element.className.trim().split(/\s+/).join('.')}` : '';
                
                // Construct a selective, clean CSS selector
                let selector = '';
                if (element.id) {
                    selector = `${tag}#${element.id}`;
                } else if (element.className && typeof element.className === 'string' && element.className.trim()) {
                    let firstClass = element.className.trim().split(/\s+/)[0];
                    selector = `${tag}.${firstClass}${typeStr}`;
                } else {
                    selector = `${tag}${typeStr}`;
                }
                
                let targetText = element.innerText || element.value || element.placeholder || 'unknown';
                targetText = targetText.trim().substring(0, 50).replace(/\\n/g, ' ');

                window.recordAction({
                    "action": "click",
                    "target": targetText,
                    "selector": selector
                });
            }, true);

            document.addEventListener('change', (e) => {
                let element = e.target;
                let tag = element.tagName.toLowerCase();
                let selector = '';
                if (element.id) {
                    selector = `${tag}#${element.id}`;
                } else if (element.className && typeof element.className === 'string' && element.className.trim()) {
                    let firstClass = element.className.trim().split(/\s+/)[0];
                    selector = `${tag}.${firstClass}`;
                } else {
                    selector = `${tag}`;
                }

                window.recordAction({
                    "action": "type",
                    "target": element.value,
                    "selector": selector
                });
            }, true);
            """
            
            page.add_init_script(js_listener_script)

            print(f"\n🌐 Navigating browser to {url}...")
            page.goto(url)
            print("🚀 Recording started! Interact with the browser window. When finished, simply close the browser.")

            # Block until user closes the window
            page.wait_for_event("close", timeout=0)
            browser.close()

            self.save_and_process_workflow(url)

    def save_and_process_workflow(self, url):
        if not self.recorded_actions:
            print("⚠️ No actions recorded. Aborting save.")
            return
            
        # 1. Save Raw Recording to Disk
        with open(self.filename, "w", encoding="utf-8") as f:
            json.dump(self.recorded_actions, f, indent=2)
        print(f"💾 Raw actions saved to: {self.filename}")

        # 2. Extract Semantic intents using LLM (IntentExtractor)
        try:
            print("🧠 Initiating Intent Extraction Agent to abstract selectors...")
            extractor = IntentExtractor()
            extractor.process_workflow(self.test_name)
            
            # Read back semantic workflow
            semantic_path = os.path.join("recordings", f"{self.test_name}_semantic.json")
            if os.path.exists(semantic_path):
                with open(semantic_path, "r", encoding="utf-8") as sf:
                    semantic_wf = json.load(sf)
                
                # Add starting URL which is needed for orchestration
                semantic_wf["starting_url"] = url
                
                # Save to database
                save_workflow(semantic_wf)
                print(f"✅ Workflow successfully saved to db.json and recordings folder!")
            else:
                print("❌ Semantic workflow file was not generated.")
        except Exception as e:
            print(f"❌ Failed to extract semantic intents: {e}")

if __name__ == "__main__":
    test_case = input("Enter a name for this test case: ").strip()
    target_url = input("Enter the starting URL: ").strip()
    
    if not test_case or not target_url:
        print("❌ Test name and URL cannot be empty!")
    else:
        recorder = ActionRecorder(test_case)
        recorder.start_recording(target_url)