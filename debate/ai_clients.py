import os
import time
from typing import List, Dict, Optional
from openai import OpenAI
from dotenv import load_dotenv

load_dotenv()


class AIDebateClient:
    def __init__(self):
        self.ai1_client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self.ai2_client = OpenAI(
            base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key="ollama"
        )
        self.openai_model = os.getenv("OPENAI_MODEL", "gpt-4-turbo-preview")
        self.ollama_model = os.getenv("OLLAMA_MODEL", "llama2")

    def get_ai1_response(self, system_prompt: str, messages: List[Dict], temperature: float = 0.7) -> Dict:
        """
        Get response from AI1 (OpenAI - Positive stance)
        """
        try:
            start_time = time.time()

            full_messages = [{"role": "system", "content": system_prompt}]
            full_messages.extend(messages)

            response = self.ai1_client.chat.completions.create(
                model=self.openai_model,
                messages=full_messages,
                temperature=temperature,
                max_tokens=1000
            )

            response_time = time.time() - start_time

            return {
                "success": True,
                "message": response.choices[0].message.content,
                "response_time": response_time,
                "token_count": response.usage.total_tokens if hasattr(response, 'usage') else None,
                "model": self.openai_model
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": f"Error getting AI1 response: {str(e)}"
            }

    def get_ai2_response(self, system_prompt: str, messages: List[Dict], temperature: float = 0.7) -> Dict:
        """
        Get response from AI2 (Ollama - Negative stance)
        """
        try:
            start_time = time.time()

            full_messages = [{"role": "system", "content": system_prompt}]
            full_messages.extend(messages)

            response = self.ai2_client.chat.completions.create(
                model=self.ollama_model,
                messages=full_messages,
                temperature=temperature,
                max_tokens=1000
            )

            response_time = time.time() - start_time

            return {
                "success": True,
                "message": response.choices[0].message.content,
                "response_time": response_time,
                "token_count": response.usage.total_tokens if hasattr(response, 'usage') else None,
                "model": self.ollama_model
            }
        except Exception as e:
            return {
                "success": False,
                "error": str(e),
                "message": f"Error getting AI2 response: {str(e)}"
            }


class DebateManager:
    def __init__(self):
        self.ai_client = AIDebateClient()
        self.default_ai1_prompt = """You are an AI debater taking a POSITIVE/SUPPORTIVE stance on the given topic.
Your role is to:
1. Present strong arguments in favor of the topic
2. Use logical reasoning and evidence
3. Be respectful but firm in your position
4. Counter opposing arguments effectively
5. Stay focused on the topic

Respond concisely but comprehensively in 2-3 paragraphs."""

        self.default_ai2_prompt = """You are an AI debater taking a NEGATIVE/OPPOSING stance on the given topic.
Your role is to:
1. Present strong arguments against the topic
2. Highlight potential risks and drawbacks
3. Use critical thinking and evidence
4. Be respectful but firm in your position
5. Counter supporting arguments effectively

Respond concisely but comprehensively in 2-3 paragraphs."""

    def start_debate(self, topic: str, user_prompt: str,
                    ai1_prompt: Optional[str] = None,
                    ai2_prompt: Optional[str] = None) -> Dict:
        """
        Initialize a debate with the given topic and prompts
        """
        return {
            "topic": topic,
            "user_prompt": user_prompt,
            "ai1_prompt": ai1_prompt or self.default_ai1_prompt,
            "ai2_prompt": ai2_prompt or self.default_ai2_prompt,
            "messages": []
        }

    def conduct_round(self, debate_context: Dict, starting_ai: str = "ai1") -> Dict:
        """
        Conduct one round of debate between AI1 and AI2
        """
        messages = debate_context.get("messages", [])

        # Add user prompt if this is the first round
        if not messages and debate_context.get("user_prompt"):
            messages.append({
                "role": "user",
                "content": f"Topic: {debate_context['topic']}\n\n{debate_context['user_prompt']}"
            })

        results = {
            "round_messages": [],
            "errors": []
        }

        # Determine order
        if starting_ai == "ai1":
            first_ai = ("ai1", self.ai_client.get_ai1_response, debate_context["ai1_prompt"])
            second_ai = ("ai2", self.ai_client.get_ai2_response, debate_context["ai2_prompt"])
        else:
            first_ai = ("ai2", self.ai_client.get_ai2_response, debate_context["ai2_prompt"])
            second_ai = ("ai1", self.ai_client.get_ai1_response, debate_context["ai1_prompt"])

        # First AI response
        ai_name, ai_func, system_prompt = first_ai
        response = ai_func(system_prompt, messages)

        if response["success"]:
            message_data = {
                "ai_type": ai_name,
                "message": response["message"],
                "response_time": response.get("response_time"),
                "token_count": response.get("token_count")
            }
            results["round_messages"].append(message_data)
            messages.append({"role": "assistant", "content": response["message"]})
        else:
            results["errors"].append({ai_name: response["error"]})

        # Second AI response
        ai_name, ai_func, system_prompt = second_ai
        response = ai_func(system_prompt, messages)

        if response["success"]:
            message_data = {
                "ai_type": ai_name,
                "message": response["message"],
                "response_time": response.get("response_time"),
                "token_count": response.get("token_count")
            }
            results["round_messages"].append(message_data)
            messages.append({"role": "assistant", "content": response["message"]})
        else:
            results["errors"].append({ai_name: response["error"]})

        debate_context["messages"] = messages
        return results

    def evaluate_debate(self, messages: List[Dict]) -> Dict:
        """
        Simple evaluation of the debate based on message analysis
        """
        ai1_messages = [m for m in messages if m.get("ai_type") == "ai1"]
        ai2_messages = [m for m in messages if m.get("ai_type") == "ai2"]

        ai1_avg_length = sum(len(m["message"]) for m in ai1_messages) / len(ai1_messages) if ai1_messages else 0
        ai2_avg_length = sum(len(m["message"]) for m in ai2_messages) / len(ai2_messages) if ai2_messages else 0

        ai1_total_tokens = sum(m.get("token_count", 0) for m in ai1_messages)
        ai2_total_tokens = sum(m.get("token_count", 0) for m in ai2_messages)

        # Simple scoring based on response quality indicators
        ai1_score = min(10, 5 + (ai1_avg_length / 100))
        ai2_score = min(10, 5 + (ai2_avg_length / 100))

        if ai1_score > ai2_score + 1:
            winner = "ai1"
        elif ai2_score > ai1_score + 1:
            winner = "ai2"
        else:
            winner = "tie"

        return {
            "ai1_score": round(ai1_score, 1),
            "ai2_score": round(ai2_score, 1),
            "winner": winner,
            "ai1_total_tokens": ai1_total_tokens,
            "ai2_total_tokens": ai2_total_tokens,
            "total_rounds": len(ai1_messages)
        }