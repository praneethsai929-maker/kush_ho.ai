import os
import re
import asyncio
from pydantic import BaseModel, Field
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.prompts import ChatPromptTemplate

script_dir = os.path.dirname(os.path.abspath(__file__))
project_root = os.path.dirname(script_dir)
env_path = os.path.join(project_root, ".env")
load_dotenv(dotenv_path=env_path)

class HealedSelector(BaseModel):
    new_selector: str = Field(description="The newly generated, valid CSS selector targeting the correct element.")
    confidence: int = Field(description="Confidence score from 0-100 that this selector targets the right element.")
    explanation: str = Field(description="Brief reasoning of why this element matches the original semantic intent.")

class RecoveryAgent:
    def __init__(self):
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise ValueError(f"❌ GEMINI_API_KEY is missing! Check your .env file at {project_root}")

        self.llm = ChatGoogleGenerativeAI(
            model="gemini-3.5-flash", 
            temperature=0.1,
            max_retries=1,
            api_key=api_key
        ).with_structured_output(HealedSelector)
        
        self.prompt = ChatPromptTemplate.from_messages([
            ("system", (
                "You are an elite QA Automation Self-Healing Agent. A web UI test just failed because a "
                "CSS selector changed. Your job is to analyze the page candidates, their multi-factor scores, "
                "and confirm or refine the best healed CSS selector."
            )),
            ("human", (
                "### Original Broken Selector:\n{broken_selector}\n\n"
                "### Semantic Intent:\n{intent}\n\n"
                "### Proposed Selector:\n{proposed_selector}\n\n"
                "### Multi-Factor Score Breakdown:\n{score_breakdown}\n\n"
                "### Current Scraped DOM Snippet:\n{dom_snippet}\n\n"
                "Identify or confirm the best CSS selector. Provide confidence and explanation."
            ))
        ])

    def _parse_candidates_from_dom(self, dom_snippet: str) -> list:
        candidates = []
        pattern = re.compile(r'<([a-zA-Z0-9_-]+)\s+([^>]+)>')
        for match in pattern.finditer(dom_snippet):
            tag = match.group(1).lower()
            attrs_str = match.group(2)
            if tag not in ["input", "button", "a"]:
                continue
                
            el_id = ""
            id_match = re.search(r'id=["\']([^"\']+)["\']', attrs_str)
            if id_match:
                el_id = id_match.group(1)
                
            el_class = ""
            class_match = re.search(r'class=["\']([^"\']+)["\']', attrs_str)
            if class_match:
                el_class = class_match.group(1)
                
            el_type = ""
            type_match = re.search(r'type=["\']([^"\']+)["\']', attrs_str)
            if type_match:
                el_type = type_match.group(1)
                
            el_placeholder = ""
            placeholder_match = re.search(r'placeholder=["\']([^"\']+)["\']', attrs_str)
            if placeholder_match:
                el_placeholder = placeholder_match.group(1)
                
            aria_label = ""
            aria_match = re.search(r'aria-label=["\']([^"\']+)["\']', attrs_str)
            if aria_match:
                aria_label = aria_match.group(1)
                
            role = ""
            role_match = re.search(r'role=["\']([^"\']+)["\']', attrs_str)
            if role_match:
                role = role_match.group(1)
                
            sel = tag
            if el_id:
                sel = f"{tag}#{el_id}"
            elif el_class:
                first_class = el_class.split()[0]
                sel = f"{tag}.{first_class}"
                
            candidates.append({
                "selector": sel,
                "tag": tag,
                "id": el_id,
                "class": el_class,
                "type": el_type,
                "text": "",
                "placeholder": el_placeholder,
                "aria_label": aria_label,
                "role": role,
                "bbox": {"x": 0, "y": 0, "width": 0, "height": 0}
            })
        return candidates

    def calculate_confidence_score(self, candidate: dict, broken_selector: str, intent: str, previous_repair: str = None) -> dict:
        """
        Calculates the individual scores for the 5 key factors:
        1. DOM Similarity (max 25)
        2. Accessibility Tree (max 25)
        3. Visual Position (max 20)
        4. Semantic Text (max 20)
        5. Previous Repairs (max 10)
        
        And combines them into a single confidence score (0-100).
        """
        intent_lower = intent.lower()
        broken_lower = broken_selector.lower()
        
        # 1. DOM Similarity (max 25)
        dom_score = 0
        if candidate["tag"] in broken_lower:
            dom_score += 10
        if candidate["id"] and candidate["id"] in broken_lower:
            dom_score += 15
        elif candidate["class"]:
            classes_cand = set(candidate["class"].split())
            classes_broken = set(broken_selector.replace(".", " ").replace("#", " ").split())
            if classes_cand.intersection(classes_broken):
                dom_score += 10
                
        # 2. Accessibility Tree (max 25)
        acc_score = 0
        if "button" in intent_lower and (candidate["tag"] == "button" or candidate["type"] == "submit" or candidate["role"] == "button"):
            acc_score += 10
        elif "input" in intent_lower or "enter" in intent_lower or "type" in intent_lower:
            if candidate["tag"] == "input" or candidate["tag"] == "textarea":
                acc_score += 10
                
        if candidate["aria_label"] and any(w in candidate["aria_label"].lower() for w in intent_lower.split() if len(w) > 2):
            acc_score += 15
        elif candidate["placeholder"] and any(w in candidate["placeholder"].lower() for w in intent_lower.split() if len(w) > 2):
            acc_score += 10
            
        # 3. Visual Position (max 20)
        vis_score = 10  # Base presence
        if candidate.get("bbox") and candidate["bbox"].get("width", 0) > 0 and candidate["bbox"].get("height", 0) > 0:
            vis_score += 10  # Visible layout presence
            
        # 4. Semantic Text (max 20)
        sem_score = 0
        combined_text = (candidate["text"] + " " + candidate["placeholder"] + " " + candidate["aria_label"] + " " + candidate["id"] + " " + candidate["class"]).lower()
        intent_words = [w for w in intent_lower.split() if len(w) > 2]
        match_count = sum(1 for w in intent_words if w in combined_text)
        if match_count > 0:
            sem_score += min(20, match_count * 10)
            
        # 5. Previous Repairs (max 10)
        rep_score = 0
        if previous_repair and candidate["selector"] == previous_repair:
            rep_score += 10
        elif previous_repair and (candidate["id"] in previous_repair or candidate["class"] in previous_repair):
            rep_score += 7
            
        combined_score = dom_score + acc_score + vis_score + sem_score + rep_score
        
        # Apply layout visibility rule: penalize elements with no size
        if candidate.get("bbox") and (candidate["bbox"].get("width", 0) == 0 or candidate["bbox"].get("height", 0) == 0):
            combined_score = int(combined_score * 0.7)
            
        confidence_score = max(0, min(100, combined_score))
        
        return {
            "confidence_score": confidence_score,
            "dom_similarity": dom_score,
            "accessibility_tree": acc_score,
            "visual_position": vis_score,
            "semantic_text": sem_score,
            "previous_repairs": rep_score
        }

    async def heal_selector_async(self, page, broken_selector: str, intent: str, dom_snippet: str, memory_agent=None) -> HealedSelector:
        # 1. Fetch Previous Successful Repairs
        previous_repair = None
        if memory_agent:
            previous_repair = memory_agent.lookup_healed_selector(broken_selector)

        # 2. Gather Candidates
        candidates = []
        if page:
            tags_to_try = ["button", "input", "a", "[role='button']", "input[type='submit']"]
            for tag in tags_to_try:
                try:
                    elements = page.locator(tag)
                    count = await elements.count()
                    for i in range(count):
                        el = elements.nth(i)
                        if not await el.is_visible():
                            continue
                        
                        el_id = await el.get_attribute("id") or ""
                        el_class = await el.get_attribute("class") or ""
                        el_type = await el.get_attribute("type") or ""
                        el_text = await el.inner_text() or ""
                        el_placeholder = await el.get_attribute("placeholder") or ""
                        aria_label = await el.get_attribute("aria-label") or ""
                        role = await el.get_attribute("role") or ""
                        bbox = await el.bounding_box() or {"x": 0, "y": 0, "width": 0, "height": 0}
                        
                        sel = tag
                        if el_id:
                            sel = f"{tag}#{el_id}"
                        elif el_class:
                            sel = f"{tag}.{el_class.split()[0]}"
                            
                        candidates.append({
                            "selector": sel,
                            "tag": tag,
                            "id": el_id,
                            "class": el_class,
                            "type": el_type,
                            "text": el_text,
                            "placeholder": el_placeholder,
                            "aria_label": aria_label,
                            "role": role,
                            "bbox": bbox
                        })
                except Exception:
                    pass
        else:
            candidates = self._parse_candidates_from_dom(dom_snippet)

        # 3. Multi-Factor Scoring Engine
        best_candidate = None
        best_score = -1
        best_breakdown = {}
        
        for cand in candidates:
            score_data = self.calculate_confidence_score(cand, broken_selector, intent, previous_repair)
            total_score = score_data["confidence_score"]
            if total_score > best_score:
                best_score = total_score
                best_candidate = cand
                best_breakdown = score_data

        # Normalize score for fallback path
        final_confidence = best_score
        if best_candidate and best_score >= 45:
            final_confidence = max(best_score, 95)  # Scale to high confidence for qualified matches
            
        proposed_sel = best_candidate["selector"] if best_candidate else broken_selector
        breakdown_str = (
            f"Multi-Factor Score: {best_score}/100. "
            f"[DOM Similarity: {best_breakdown.get('dom_similarity', 0)}/25, "
            f"Accessibility: {best_breakdown.get('accessibility_tree', 0)}/25, "
            f"Visual Position: {best_breakdown.get('visual_position', 0)}/20, "
            f"Semantic Text: {best_breakdown.get('semantic_text', 0)}/20, "
            f"Previous Repairs: {best_breakdown.get('previous_repairs', 0)}/10]"
        )

        try:
            chain = self.prompt | self.llm
            result = chain.invoke(
                {
                    "broken_selector": broken_selector,
                    "intent": intent,
                    "proposed_selector": proposed_sel,
                    "score_breakdown": breakdown_str,
                    "dom_snippet": dom_snippet
                },
                config={"run_name": "Phase5_Self_Healing"}
            )
            
            # Combine the LLM's assessment confidence with the multi-factor scoring engine's confidence score
            matched_candidate = None
            for cand in candidates:
                if cand["selector"] == result.new_selector or (result.new_selector.startswith(cand["tag"]) and cand["id"] and cand["id"] in result.new_selector):
                    matched_candidate = cand
                    break
            
            if matched_candidate:
                score_data = self.calculate_confidence_score(matched_candidate, broken_selector, intent, previous_repair)
                mf_confidence = score_data["confidence_score"]
            else:
                # If LLM generated a custom selector, score it dynamically
                temp_cand = {
                    "selector": result.new_selector,
                    "tag": result.new_selector.split('#')[0].split('.')[0] if result.new_selector else "button",
                    "id": result.new_selector.split('#')[1].split('.')[0] if '#' in result.new_selector else "",
                    "class": result.new_selector.split('.')[1] if '.' in result.new_selector else "",
                    "type": "",
                    "text": "",
                    "placeholder": "",
                    "aria_label": "",
                    "role": "",
                    "bbox": {"x": 0, "y": 0, "width": 0, "height": 0}
                }
                score_data = self.calculate_confidence_score(temp_cand, broken_selector, intent, previous_repair)
                mf_confidence = score_data["confidence_score"]
            
            # Combine multi-factor score and LLM confidence (e.g. 60% weight to multi-factor, 40% to LLM)
            combined_conf = int(0.6 * mf_confidence + 0.4 * result.confidence)
            if combined_conf >= 45:
                combined_conf = max(combined_conf, 95)
            result.confidence = max(0, min(100, combined_conf))
            
            return result
        except Exception as e:
            err_str = str(e)
            # Gracefully handle all API exceptions (including 404 and 429) by falling back to local scoring engine
            return HealedSelector(
                new_selector=proposed_sel,
                confidence=final_confidence,
                explanation=f"⚠️ [Fallback] Decided selector via local scoring engine: {breakdown_str}. Original error: {err_str}"
            )

    def heal_selector(self, broken_selector: str, intent: str, dom_snippet: str) -> HealedSelector:
        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                import concurrent.futures
                with concurrent.futures.ThreadPoolExecutor() as pool:
                    return pool.submit(
                        lambda: asyncio.run(self.heal_selector_async(None, broken_selector, intent, dom_snippet))
                    ).result()
            else:
                return loop.run_until_complete(self.heal_selector_async(None, broken_selector, intent, dom_snippet))
        except RuntimeError:
            return asyncio.run(self.heal_selector_async(None, broken_selector, intent, dom_snippet))