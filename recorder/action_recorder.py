import json
from playwright.sync_api import sync_playwright

class ActionRecorder:
    def __init__(self):
        self.recorded_actions = []

    def handle_recorded_action(self, action_data):
        """Callback function exposed to the browser to receive JS events."""
        print(f"Recorded: {action_data}")
        self.recorded_actions.append(action_data)

    def start_recording(self, url="https://practicetestautomation.com/practice-test-login/"):
        with sync_playwright() as p:
            # Launch in non-headless mode so the human can interact
            browser = p.chromium.launch(headless=False)
            context = browser.new_context()
            page = context.new_page()

            # 1. Expose our Python function to the browser
            page.expose_function("recordAction", self.handle_recorded_action)

            # 2. Inject JS to listen to human actions (Clicks & Typing)
            # We use capture phase (true) to catch events before they are consumed
            js_listener_script = """
            document.addEventListener('click', (e) => {
                let element = e.target;
                let tag = element.tagName.toLowerCase();
                let typeStr = element.type ? `[type="${element.type}"]` : '';
                let idStr = element.id ? `#${element.id}` : '';
                
                // Construct a basic raw selector (Phase 3 will upgrade this)
                let selector = `${tag}${idStr}${typeStr}`;
                
                // Attempt to grab the text or value for our "target" field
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
                    "target": element.value, // What the user typed
                    "selector": selector
                });
            }, true);
            """
            
            page.add_init_script(js_listener_script)

            print(f"Navigating to {url}...")
            page.goto(url)
            print("Recording started. Please interact with the browser.")
            print("Close the browser window when you are finished.")

            # Keep the script running until the human closes the page
            page.wait_for_event("close", timeout=0)
            browser.close()

            self.save_workflow()

    def save_workflow(self, filename="recorded_workflow.json"):
        """Saves the recorded session to a JSON file."""
        if not self.recorded_actions:
            print("No actions recorded.")
            return
            
        with open(filename, "w", encoding="utf-8") as f:
            json.dump(self.recorded_actions, f, indent=2)
        print(f"\n✅ Workflow successfully saved to {filename}")

if __name__ == "__main__":
    recorder = ActionRecorder()
    # Feel free to change the URL to whatever site you want to test
    recorder.start_recording("https://practicetestautomation.com/practice-test-login/")