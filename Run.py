# Databricks notebook source
# MAGIC %load_ext autoreload
# MAGIC %autoreload 2

# COMMAND ----------

# MAGIC %pip install langchain-core langchain-community langgraph langchain-text-splitters langchain-huggingface sentence-transformers faiss-cpu databricks-langchain pydantic>=2.0.0

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

from langchain_core.messages import HumanMessage
from langchain_community.chat_models import ChatDatabricks
from langchain_text_splitters import RecursiveCharacterTextSplitter
import langgraph

print("✅ Environment is clean and ready")


# COMMAND ----------

import sys
sys.path.append("/Workspace/Users/divya02698@gmail.com/(Clone) AI Quest")

# COMMAND ----------

from langchain_core.messages import HumanMessage
from app.agent import agent_app

print("agent_app loaded")

# COMMAND ----------

import mlflow
mlflow.langchain.autolog(log_traces=True)

# COMMAND ----------

agent_app.invoke({'messages':['What was the status of flight UA123 on 2023-01-01?']})

# COMMAND ----------

state = {"messages": []}
turn_id = 0

while True:
    user_input = input("\nUser: ")
    if user_input.lower() in ["quit", "exit"]:
        break

    turn_id += 1

    # Clear per-turn state
    for key in ("final_answer", "intent", "flight_facts", "policy_context"):
        state.pop(key, None)

    state["messages"].append(HumanMessage(content=user_input))

    result = agent_app.invoke(state); state = result if result is not None else {}

    final_answer = state.get("final_answer", "")
    print(f"Agent: {final_answer}")
    # What was the status of flight UA123 on 2023-01-01?
    # Since it was cancelled, is United required to provide me with a hotel?
    #1st case What was the status of flight OO5265 on 2023-12-25?
    # 2nd case Since it was cancelled, am I entitled to a hotel?
    # 3rd What if it was due to weather?


# COMMAND ----------

# =========================
# Reliability Evaluation
# =========================

test_cases = [
    {
        "query": "What was the status of flight UA123 on 2023-01-01?",
        "expected_keywords": ["not find", "couldn’t find", "dot"]
    },
    {
        "query": "Since it was cancelled, is United required to provide me with a hotel?",
        "expected_keywords": ["hotel", "accommodation", "not a lawyer"]
    }
]

print("\n🔎 Running Reliability Checks...\n")

for test in test_cases:
    response = agent_app.invoke(
        {"messages": [HumanMessage(content=test["query"])]}
    )
    answer = response.get("final_answer", "").lower()

    passed = any(keyword in answer for keyword in test["expected_keywords"])
    print(f"Query: {test['query']}")
    print(f"Pass: {passed}")
    print("-" * 50)


# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT *
# MAGIC FROM hive_metastore.default.ontime_cleaned
# MAGIC WHERE IATA_CODE_Reporting_Airline = 'OO'
# MAGIC   AND Flight_Number_Reporting_Airline = 123
# MAGIC LIMIT 5;
# MAGIC

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT *
# MAGIC FROM hive_metastore.default.ontime_cleaned
# MAGIC LIMIT 1;
# MAGIC

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT *
# MAGIC FROM hive_metastore.default.ontime_cleaned
# MAGIC WHERE IATA_CODE_Reporting_Airline = 'UA'
# MAGIC   AND Flight_Number_Reporting_Airline = 123
# MAGIC LIMIT 5;
# MAGIC

# COMMAND ----------

# MAGIC %sql
# MAGIC SELECT
# MAGIC     IATA_CODE_Reporting_Airline,
# MAGIC     Flight_Number_Reporting_Airline,
# MAGIC     FlightDate,
# MAGIC     CancellationCode
# MAGIC FROM hive_metastore.default.ontime_cleaned
# MAGIC WHERE Cancelled = 1
# MAGIC   AND CancellationCode IS NOT NULL
# MAGIC LIMIT 5;
# MAGIC

# COMMAND ----------

agent_app