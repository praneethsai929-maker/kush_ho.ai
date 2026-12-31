import os
import sys
from typing import Optional, Dict, Any

# Ensure project root is in path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from database.db_utils import get_memory, add_healed_selector, add_generated_data

class MemoryAgent:
    def __init__(self):
        pass

    def lookup_healed_selector(self, broken_selector: str) -> Optional[str]:
        """Check if we have previously healed this selector successfully."""
        mem = get_memory()
        healed_selectors = mem.get("healed_selectors", {})
        if broken_selector in healed_selectors:
            healed_info = healed_selectors[broken_selector]
            print(f"🧠 [Memory Hit] Found healed selector for `{broken_selector}` -> `{healed_info['new_selector']}` (Confidence: {healed_info['confidence']}%)")
            return healed_info["new_selector"]
        return None

    def store_healing(self, broken_selector: str, intent: str, new_selector: str, confidence: int, explanation: str):
        """Save a new healed selector to disk memory."""
        print(f"🧠 [Memory Write] Saving healing link: `{broken_selector}` -> `{new_selector}`")
        add_healed_selector(broken_selector, intent, new_selector, confidence, explanation)

    def store_generated_data(self, context: str, fields: Dict[str, Any], rationale: str):
        """Record generated test data variables."""
        print(f"🧠 [Memory Write] Recording generated data for context '{context}': {fields}")
        add_generated_data(context, fields, rationale)

    def get_latest_generated_data(self, context: str) -> Optional[Dict[str, Any]]:
        """Retrieve the last successfully generated data for a context (e.g. signup email)."""
        mem = get_memory()
        generated_data_list = mem.get("generated_data", [])
        # Find latest matching context
        for item in reversed(generated_data_list):
            if item.get("context") == context:
                return item.get("fields")
        return None
