from typing import TypedDict, Optional, List, Annotated
import re
import logging

from databricks_langchain import ChatDatabricks
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from langgraph.graph import StateGraph, START, END
from langgraph.graph.message import add_messages

from app.tools import get_flight_status
from app.retrieval import build_policy_retriever

# =========================
# Logging Configuration
# =========================

LOG_FILE = "passenger_advocate_app.log"

logging.getLogger().setLevel(logging.ERROR)

logger = logging.getLogger("PassengerAdvocateAgent")
logger.setLevel(logging.INFO)

formatter = logging.Formatter(
    "%(asctime)s | %(levelname)s | %(message)s"
)

file_handler = logging.FileHandler(LOG_FILE)
file_handler.setFormatter(formatter)

logger.handlers = []  # prevent duplicate handlers
logger.addHandler(file_handler)

NOISY_LOGGERS = [
    "pyspark",
    "py4j",
    "databricks",
    "sentence_transformers",
    "transformers",
    "faiss",
    "torch",
    "urllib3",
    "httpx",
    "langchain",
]

for noisy in NOISY_LOGGERS:
    logging.getLogger(noisy).setLevel(logging.ERROR)

# =========================
# LLM & Retriever
# =========================

LLM_ENDPOINT = "databricks-gpt-5-nano"

llm = ChatDatabricks(endpoint=LLM_ENDPOINT, temperature=1.0)
policy_retriever = build_policy_retriever()

# =========================
# Agent State Definition
# =========================

class AgentState(TypedDict, total=False):
    messages: Annotated[List[BaseMessage], add_messages]
    intent: Optional[str]
    flight_number: Optional[str]
    flight_date: Optional[str]
    flight_facts: Optional[dict]
    policy_context: Optional[str]
    final_answer: Optional[str]

# =========================
# Utility Functions
# =========================

def _extract_flight_and_date(text: str):
    """
    Extracts flight number (e.g., UA123) and date (YYYY-MM-DD) from text.
    """
    flight_match = re.search(r"\b([A-Z]{2}\s?\d{1,4})\b", text)
    date_match = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)

    return (
        flight_match.group(1).replace(" ", "") if flight_match else None,
        date_match.group(1) if date_match else None,
    )

# =========================
# LangGraph Nodes
# =========================

def route_intent(state: AgentState):
    """
    Routes user input to either flight-status reasoning or policy-based reasoning.
    Defaults to policy reasoning if intent is unclear or messages are missing.
    """
    logger.info("Entering node: route_intent")

    messages = state.get("messages", [])
    if not messages:
        logger.warning("No messages found. Defaulting to rights_policy.")
        return {"intent": "rights_policy"}

    text = messages[-1].content.lower()

    if "status" in text or "flight" in text:
        logger.info("Intent classified as: flight_status")
        return {"intent": "flight_status"}

    logger.info("Intent classified as: rights_policy")
    return {"intent": "rights_policy"}


def extract_entities(state: AgentState):
    """
    Extracts required entities for flight lookup.
    Safely stops traversal if required entities are missing.
    """
    logger.info("Entering node: extract_entities")

    messages = state.get("messages", [])
    if not messages:
        logger.error("No messages available for entity extraction.")
        return {"final_answer": "Please provide a flight number and date."}

    text = messages[-1].content
    flight, date = _extract_flight_and_date(text)

    logger.info(f"Extracted flight_number={flight}, flight_date={date}")

    if not flight or not date:
        logger.warning("Missing flight number or date.")
        return {
            "flight_number": flight,
            "flight_date": date,
            "final_answer": "Please provide both a flight number and a flight date (YYYY-MM-DD).",
        }

    return {"flight_number": flight, "flight_date": date}


def flight_tool_node(state: AgentState):
    """
    Calls the flight status tool.
    Any tool failure degrades safely to 'not found'.
    """
    logger.info("Entering node: flight_tool_node")

    try:
        facts = get_flight_status(
            state.get("flight_number"),
            state.get("flight_date"),
        )
    except Exception as e:
        logger.error(f"Flight tool execution failed: {e}")
        facts = {"found": False}

    logger.info(f"Flight tool response: {facts}")
    return {"flight_facts": facts}


def policy_retrieval_node(state: AgentState):
    """
    Retrieves airline / DOT policy context.
    Falls back to general guidance if retrieval fails.
    """
    logger.info("Entering node: policy_retrieval_node")

    messages = state.get("messages", [])
    base_query = messages[-1].content if messages else ""
    facts = state.get("flight_facts", {})

    try:
        if facts:
            airline = facts.get("airline_code", "")
            status = facts.get("status", "unknown")
            query = f"{airline} policy for {status} flights. {base_query}"
        else:
            query = base_query

        logger.info(f"Policy retrieval query: {query}")
        context = policy_retriever.retrieve(query)

        if not context.strip():
            raise ValueError("Empty policy context")

    except Exception as e:
        logger.warning(f"Policy retrieval failed: {e}")
        context = "General airline policies apply. Specific entitlements may vary."

    return {"policy_context": context}


def answer_node(state: AgentState):
    """
    Produces the final user-facing answer.
    Ensures deterministic behavior and guards against hallucination.
    """
    logger.info("Entering node: answer_node")

    if state.get("final_answer"):
        logger.info("Final answer already set. Skipping generation.")
        return state

    facts = state.get("flight_facts") or {}

    # Deterministic flight status response
    if state["intent"] == "flight_status":
        if not facts.get("found"):
            reply = (
                f"I couldn’t find flight {state.get('flight_number')} "
                f"on {state.get('flight_date')} in the DOT on-time dataset. "
                "Please double-check the details."
            )
            return {"final_answer": reply, "messages": [HumanMessage(content=reply)]}

        reply = (
            f"Flight {facts['flight_number']} on {facts['flight_date']} "
            f"was {facts['status']}."
        )
        return {"final_answer": reply, "messages": [HumanMessage(content=reply)]}

    # Policy-based reasoning (LLM)
    try:
        system = SystemMessage(content=(
            "You are a Passenger Advocate Agent. "
            "Use only the provided airline policy context. "
            "Include a brief disclaimer: 'I’m not a lawyer.' "
            "Do not assume facts not explicitly stated."
        ))

        user_prompt = HumanMessage(content=f"""
Question: {state["messages"][-1].content}
Flight facts: {facts}
Policy context: {state.get("policy_context", "")}
""")

        resp = llm.invoke([system, user_prompt])
        return {"final_answer": resp.content.strip(), "messages": [resp]}

    except Exception as e:
        logger.error(f"LLM generation failed: {e}")
        fallback = (
            "I’m not a lawyer, but airline obligations depend on the cause of the delay "
            "and the airline’s policy. You may want to contact the airline directly."
        )
        return {"final_answer": fallback, "messages": [HumanMessage(content=fallback)]}

# =========================
# Graph Construction
# =========================

def build_agent():
    g = StateGraph(AgentState)

    g.add_node("route", route_intent)
    g.add_node("extract", extract_entities)
    g.add_node("flight", flight_tool_node)
    g.add_node("policy", policy_retrieval_node)
    g.add_node("answer", answer_node)

    g.add_edge(START, "route")
    g.add_conditional_edges(
        "route",
        lambda s: s["intent"],
        {
            "flight_status": "extract",
            "rights_policy": "policy",
        },
    )
    g.add_edge("extract", "flight")
    g.add_edge("flight", "policy")
    g.add_edge("policy", "answer")
    g.add_edge("answer", END)

    return g.compile()


agent_app = build_agent()
