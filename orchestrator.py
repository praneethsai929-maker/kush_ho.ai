import os
import json

from agents.data_generator import DataGenerationAgent
from agents.recovery_agent import RecoveryAgent

class UnifiedTestOrchestrator:
    def __init__(self):
        print("🤖 Initializing Autonomous QA Control Orchestrator...")
        self.data_agent = DataGenerationAgent()
        self.recovery_agent = RecoveryAgent()

    def patch_test_file(self, file_path: str, action_index: int, new_selector: str):
        """Permanently updates the test configuration JSON file on disk."""
        try:
            with open(file_path, 'r') as f:
                data = json.load(f)

            old_selector = data["actions"][action_index].get("selector", "Unknown")
            data["actions"][action_index]["selector"] = new_selector
            
            with open(file_path, 'w') as f:
                json.dump(data, f, indent=4)
                
            print(f"💾 [Disk Patch Successful] Orchestrator updated step {action_index}.")
            print(f"   ↳ Old: `{old_selector}` -> New: `{new_selector}`")
        except Exception as e:
            print(f"❌ Orchestrator failed to write patch to disk: {e}")

    def run_workflow(self, test_json_path: str):
        print(f"\n📂 Loading Workflow Target Configuration: {test_json_path}")
        
        if not os.path.exists(test_json_path):
            print(f"❌ Error: {test_json_path} not found.")
            return
            
        with open(test_json_path, 'r') as f:
            workflow = json.load(f)
            
        print(f"🏃 Starting Test Automation Suite: '{workflow['test_case_name']}'")
        actions = workflow.get("actions", [])

        for idx, action in enumerate(actions):
            print(f"\n▶️ Executing Step {action['step']}: [{action['intent']}]")
            
            if action['step'] == 0:
                print(f"🔍 Attempting to locate element using locator: `{action['selector']}`")
                print("💥 RUNTIME ERROR: ElementNotFoundException! DOM structure has mutated.")
                
                mocked_mutated_dom = """
                <div class="header-nav">
                    <input class="global-search" type="text" id="nav-search-input" placeholder="Search...">
                </div>
                """
                
                print("⚠️ Orchestrator invoking Recovery Agent for self-healing...")
                healing_result = self.recovery_agent.heal_selector(
                    broken_selector=action['selector'],
                    intent=action['intent'],
                    dom_snippet=mocked_mutated_dom
                )
                
                if healing_result.confidence >= 80:
                    print(f"🎯 Recovery Agent Found Match: `{healing_result.new_selector}` ({healing_result.confidence}% confidence)")
                    self.patch_test_file(test_json_path, idx, healing_result.new_selector)
                    print("🚀 Resuming current execution step with the updated selector!")
                else:
                    print("❌ AI Confidence too low. Terminating workflow execution.")
                    return

            elif action['step'] == 1:
                print(f"✍️ Submitting input parameters using payload value: `{action['value']}`")
                print("💥 RUNTIME ERROR: ValidationConstraintError! Account registration failed.")
                
                mock_db_error = f"SQL Error: Unique index conflict. Email address '{action['value']}' already exists in users registry."
                print(f"   ↳ System Message: \"{mock_db_error}\"")
                
                print("⚠️ Orchestrator invoking Data Generation Agent for remediation...")
                remediation = self.data_agent.generate_remediation_data(
                    test_context=workflow['context'],
                    failed_fields=["email"],
                    error_message=mock_db_error
                )
                
                print(f"✨ Data Agent Remediation Strategy:")
                print(f"   ↳ Rationale: {remediation.rationale}")
                print(f"   ↳ Adjusted Field Values: {remediation.updated_fields}")
                print("🚀 Form inputs re-populated. Test execution cleared successfully!")

        print("\n--------------------------------------------------")
        print("📊 Orchestrator Summary: Pipeline complete. All errors healed autonomously.")

if __name__ == "__main__":
    test_suite_file = os.path.join("recordings", "sreach_test_semantic.json")
    orchestrator = UnifiedTestOrchestrator()
    orchestrator.run_workflow(test_suite_file)