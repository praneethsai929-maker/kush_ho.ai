import json
import os
import asyncio
from playwright.async_api import async_playwright, TimeoutError as PlaywrightTimeoutError

class ReplayEngine:
    def __init__(self, test_name):
        self.workflow_file = os.path.join("recordings", f"{test_name}.json")
        self.max_retries = 3

    async def execute_action(self, page, action):
        selector = action['selector']
        action_type = action['action']
        target_value = action['target']

        for attempt in range(self.max_retries):
            try:
                element = page.locator(selector)
                await element.wait_for(state="visible", timeout=5000)

                if action_type == "click":
                    await element.click()
                elif action_type == "type":
                    await element.fill(target_value)
                return

            except PlaywrightTimeoutError:
                print(f"  [Attempt {attempt + 1}/{self.max_retries}] Timeout waiting for: {selector}. Retrying...")
                await page.wait_for_timeout(1000)
            except Exception as e:
                print(f"  [Attempt {attempt + 1}/{self.max_retries}] Error: {str(e)}. Retrying...")
                await page.wait_for_timeout(1000)

        raise Exception(f"❌ Failed to execute '{action_type}' on '{selector}' after {self.max_retries} attempts.")

    async def run(self, fallback_url):
        if not os.path.exists(self.workflow_file):
            print(f"❌ Error: Could not find workflow file at {self.workflow_file}")
            return

        with open(self.workflow_file, 'r', encoding='utf-8') as f:
            actions = json.load(f)

        print(f"\nLoaded {len(actions)} actions from '{self.workflow_file}'. Starting Replay Engine...")

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=False)
            page = await browser.new_page()

            print(f"Navigating to baseline URL: {fallback_url}")
            await page.goto(fallback_url)

            for step, action in enumerate(actions, 1):
                print(f"\nStep {step}: {action['action'].upper()} -> '{action['target']}'")
                await self.execute_action(page, action)

            print("\n✅ Workflow replay completed successfully!")
            await page.wait_for_timeout(3000)
            await browser.close()

if __name__ == "__main__":
    test_case = input("Enter the name of the test case you want to replay (e.g., login_test): ").strip()
    
    # We ask for the URL to make sure it navigates to the exact site matching the test case
    base_url = input("Enter the target URL for replay: ").strip()

    if not test_case or not base_url:
        print("❌ Test name and URL cannot be empty!")
    else:
        engine = ReplayEngine(test_case)
        asyncio.run(engine.run(base_url))