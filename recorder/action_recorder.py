import json
import os
from playwright.sync_api import sync_playwright

class ActionRecorder:
    def __init__(self, test_name):
        self.recorded_actions = []
        # Ensure the filename points inside the recordings directory
        self.filename = os.path.join("recordings", f"{test_name}.json")

    def handle_recorded_action(self, action_data):
        print(f"Recorded: {action_data}")
        self.recorded_actions.append(action_data)

    def start_recording(self, url):
        # Create recordings folder if it somehow doesn't exist
        os.makedirs("recordings", exist_ok=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            page = context.new_page()

            page.expose_function("recordAction", self.handle_recorded_action)

            js_listener_script = """
            document.addEventListener('click', (e) => {
                let element = e.target;
                let tag = element.tagName.toLowerCase();
                let typeStr = element.type ? `[type="${element.type}"]` : '';
                let idStr = element.id ? `#${element.id}` : '';
                let selector = `${tag}${idStr}${typeStr}`;
                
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
                let idStr = element.id ? `#${element.id}` : '';
                let selector = `${tag}${idStr}`;

                window.recordAction({
                    "action": "type",
                    "target": element.value,
                    "selector": selector
                });
            }, true);
            """
            
            page.add_init_script(js_listener_script)

            print(f"\nNavigating to {url}...")
            page.goto(url)
            print("Recording started. Interact with the browser and close it when done.")

            page.wait_for_event("close", timeout=0)
            browser.close()

            self.save_workflow()

    def save_workflow(self):
        if not self.recorded_actions:
            print("No actions recorded.")
            return
            
        with open(self.filename, "w", encoding="utf-8") as f:
            json.dump(self.recorded_actions, f, indent=2)
        print(f"\n✅ Workflow successfully saved to: {self.filename}")

if __name__ == "__main__":
    # 1. Ask user for custom filename and URL dynamically
    test_case = input("Enter a name for this test case (e.g., login_test): ").strip()
    target_url = input("Enter the starting URL (e.g., https://practicetestautomation.com/practice-test-login/): ").strip()
    
    if not test_case or not target_url:
        print("❌ Test name and URL cannot be empty!")
    else:
        recorder = ActionRecorder(test_case)
        recorder.start_recording(target_url)