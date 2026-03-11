# Passenger Advocate Agent
# 
## Process, Architecture, and Design Rationale
## 
## 1. Architecture
### High-Level Overview

This system implements a Passenger Advocate Agent using LangGraph to orchestrate multi-step reasoning across both structured data (flight records) and unstructured data (airline policy text).

The agent’s responsibilities are to:

Understand the user’s intent

Determine which data source(s) are relevant

Execute the appropriate tools in the correct order

Synthesize a grounded, human-readable response

## 2.  Architecture Diagram

![FLOW DIAGRAM](./data/DBFS/FD.png)

### Why This Architecture?
- LangGraph makes reasoning steps explicit, debuggable, and auditable
- State is preserved across nodes and turns (e.g., flight_facts)
- The LLM is never allowed to directly query data sources
- Each node has a single, well-defined responsibility
- Tool-first execution prevents hallucinated answers
- This mirrors how a real production-grade agent would be structured.

## 2. Stateful Orchestration

The agent operates over a shared AgentState object that persists across nodes and turns:

- intent – routing decision
- flight_number, flight_date – extracted entities
- flight_facts – results from SQL execution
- policy_context – retrieved airline policy passages
- final_answer – synthesized user response

This design enables multi-turn reasoning while maintaining correctness.

### Example

### Turn 1
“What was the status of flight OO5265 on 2023-12-25?”
→ SQL lookup
→ flight_facts = {status: Cancelled}

### Turn 2
“Since it was cancelled, am I entitled to a hotel?”
→ Reuse flight_facts
→ Retrieve policy
→ Explain eligibility conditions

If required entities are missing in a follow-up turn, the agent safely falls back to policy-only reasoning rather than inferring facts.

## 3. Trade-offs
### What I Optimized For (Demo Scope)

Rule-based intent routing instead of a learned classifier

- In-memory FAISS vector store
- Simple heuristics for flight status (Cancelled / Delayed / On Time)
- Single-row SQL lookup per flight

These choices allowed focus on agent reasoning quality rather than infrastructure complexity.

### What I Would Change for Production (10M+ Users)
### Area	       Improvement
Intent Routing	   Classifier or router model
Vector Store	   Managed service (Databricks Vector Search / Pinecone)
SQL Access	       Parameterized queries, caching, retry logic
Reliability	       Circuit breakers, backoff, timeouts
Observability	   Structured tracing (OpenTelemetry)
Latency	           Async execution, batching
Cost	           Smaller synthesis models + response caching

## 4. Retrospective
### Hardest Parts

- Ensuring state persistence across turns
- Preventing the LLM from hallucinating flight data
- Handling false assumptions in follow-up questions
- Debugging LangGraph state merge behavior

### Where the Agent Initially Failed

- Follow-up questions lost context
- Intent routing occasionally chose incorrect paths
- Missing dependencies caused runtime failures
- Real DOT data returned empty SQL results

Each issue was resolved incrementally, resulting in a more robust final system.

### Key Learnings

- Agent reliability depends more on control flow than prompts
- LangGraph makes reasoning transparent and explainable
- State design matters more than model choice
- Real-world data constraints dominate system behavior

## 5. AI Usage Disclosure (Required)

I used AI tools (ChatGPT) as a learning and validation aid, not as a source of finished code.

### AI was used to:

- Learn and validate LangGraph orchestration patterns
- Compare alternative agent designs (single-shot vs tool-first)
- Sanity-check architectural decisions
- Draft early prompt wording, later refined manually

##AI was not used to generate the final implementation.

### All core logic—including:

- SQL queries against ontime_cleaned
- LangGraph state schema and node wiring
- Intent routing logic
- Tool integration (SQL + policy retrieval)
- Follow-up reasoning and guardrails
- Error handling and debugging

was designed, implemented, tested, and corrected manually.

I can clearly explain:

- Why each node exists
- How state evolves across turns
- Why a given tool is selected
- How incorrect user assumptions are handled
- Where the system would fail and how to harden it

## 6. Application Logs & Execution Trace
### Runtime Observability

The agent emits structured logs at every LangGraph node boundary.
Logs are written exclusively to passenger_advocate_app.log and are never surfaced to the user.

## What Is Logged

Each request produces a deterministic execution trace:

- Intent routing decision
- Entity extraction results
- Tool execution (SQL / retrieval)
- Policy augmentation logic
- Answer generation path

## Example Execution Trace
2026-01-18 18:04:26 | INFO | Entering node: route_intent
2026-01-18 18:04:26 | INFO | Intent classified as: flight_status
2026-01-18 18:04:26 | INFO | Entering node: extract_entities
2026-01-18 18:04:26 | INFO | Extracted flight_number=OO5265, flight_date=2023-12-25
2026-01-18 18:04:26 | INFO | Entering node: flight_tool_node
2026-01-18 18:04:27 | INFO | Flight tool response: {'found': True, 'status': 'Cancelled'}
2026-01-18 18:04:28 | INFO | Entering node: policy_retrieval_node
2026-01-18 18:04:28 | INFO | Policy context successfully retrieved
2026-01-18 18:04:28 | INFO | Entering node: answer_node

## Why This Matters

- Debuggable – Every decision is inspectable
- Auditable – Suitable for compliance and incident review
- Production-grade – Mirrors real agent observability practices

## 7. SQL Proof of Data Grounding

All flight status answers are grounded in real DOT on-time data.

### Dataset Inspection
SELECT *
FROM hive_metastore.default.ontime_cleaned
LIMIT 1;

###Cancelled Flights Example
SELECT
  IATA_CODE_Reporting_Airline,
  Flight_Number_Reporting_Airline,
  FlightDate,
  CancellationCode
FROM hive_metastore.default.ontime_cleaned
WHERE Cancelled = 1
  AND CancellationCode IS NOT NULL
LIMIT 5;

This data directly feeds the agent’s flight_tool_node.

##8. Reliability & Safety Considerations

- Guardrails prevent hallucinated flight status
- SQL must execute before answering flight questions
- Policy answers are grounded in retrieved context only
- User assumptions are validated against known facts
- Clear legal disclaimers are provided where appropriate

## 9. Conclusion

This project demonstrates:

- Agentic orchestration using LangGraph
- Multi-step reasoning over real data
- Tool-based decision making
- RAG-based policy interpretation
- Production-oriented design thinking

The agent satisfies all functional, reasoning, and reliability requirements of the Rearc technical assessment.