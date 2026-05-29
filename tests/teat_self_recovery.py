import sys
import os

# Ensure the project root is in the Python path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from agents.recovery_agent import RecoveryAgent

def run_self_healing_simulation():
    print("🚀 Initializing Self-Healing Engine Simulation...\n")
    try:
        agent = RecoveryAgent()
    except Exception as e:
        print(f"❌ Initialization Failed: {e}")
        return

    # THE SCENARIO: 
    # In Phase 2, we recorded a click on `<input id="twotabsearchtextbox">`.
    # Today, the UI team pushed an update. The ID is gone, and the HTML structure changed entirely.
    
    broken_selector = 'input#twotabsearchtextbox[type="text"]'
    semantic_intent = "focus_search_input_field for finding products"
    
    # The Replay Engine catches the failure and scrapes the current DOM state:
    scraped_dom_snippet = """
    <div class="nav-search-bar">
        <div class="search-dropdown">All Departments</div>
        <input class="global-search-box search-active" type="text" id="nav-search-input" placeholder="Search products..." aria-label="Search">
        <button class="submit-search-btn" type="submit">Go</button>
    </div>
    """
    
    print(f"💥 ERROR: Element not found: {broken_selector}")
    print("⏳ Test execution paused. Initiating AI Recovery Agent...\n")
    
    try:
        # Pass the broken state to Gemini
        healed_data = agent.heal_selector(
            broken_selector=broken_selector,
            intent=semantic_intent,
            dom_snippet=scraped_dom_snippet
        )
        
        print("✅ Recovery Agent successfully mapped the new UI state!")
        print(f"🎯 Healed Selector: {healed_data.new_selector}")
        print(f"📊 Confidence:      {healed_data.confidence}%")
        print(f"💡 Explanation:     {healed_data.explanation}\n")
        
        if healed_data.confidence > 80:
            print(f"🚀 Replay Engine resuming test execution using: {healed_data.new_selector}")
        else:
            print("⚠️ Confidence too low. Escalating to human QA engineer.")
            
    except Exception as e:
        print(f"❌ Healing Failed: {e}")

if __name__ == "__main__":
    run_self_healing_simulation()