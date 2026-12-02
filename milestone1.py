import os
from langchain_community.llms import Ollama
from langchain.agents import initialize_agent, AgentType
from langchain_community.tools import DuckDuckGoSearchRun

# 1. Initialize your local Mac Ollama model
llm = Ollama(model="qwen2.5:0.5b")

# 2. Initialize the tool
search_tool = DuckDuckGoSearchRun()
tools = [search_tool]

# 3. Initialize the Agent
agent = initialize_agent(
    tools,
    llm,
    agent=AgentType.ZERO_SHOT_REACT_DESCRIPTION,
    verbose=True,
    max_iterations=4,
    handle_parsing_errors=True
)

# 4. Prompt the user for live input
user_prompt = input("Enter your soccer trip request: ")

print("\nStarting Agentic Run...\n")
result = agent.run(user_prompt)
print("\nFinal Output:", result)