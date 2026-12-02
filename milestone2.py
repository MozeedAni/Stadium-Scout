import os
import googlemaps
import gradio as gr
from langchain_ollama import OllamaLLM
from langchain.agents import initialize_agent, AgentType
from langchain.tools import tool
from langchain_community.tools import DuckDuckGoSearchRun
from dotenv import load_dotenv
from langchain.memory import ConversationBufferMemory

# 1. Load API Keys
load_dotenv()
gmaps_api_key = os.getenv("GOOGLE_MAPS_API_KEY")
gmaps = googlemaps.Client(key=gmaps_api_key) if gmaps_api_key else None

# 2. Initialize Local Ollama LLM
llm = OllamaLLM(model="llama3.2:1b")

# 3. Create the Custom Google Maps Tool
@tool
def google_maps_food_near_stadium(search_query: str) -> str:
    """Uses Google Maps to find food or bars near a stadium, prioritizing places that cater to the supported team.
    Input MUST be a single string formatted exactly like this: Stadium Name and City | Team Name | Radius in miles.
    Example: Wembley Stadium, London | Arsenal | 5"""
    if not gmaps:
        return "Error: Google Maps API key is missing."

    try:
        parts = [p.strip() for p in search_query.split('|')]
        if len(parts) != 3:
            return "Error: Input must be formatted exactly as 'Stadium, City | Team | Radius'."

        stadium_name_and_city = parts[0]
        team_name = parts[1]
        radius_miles = int(parts[2])

        # Human Gate Logic
        if radius_miles > 10:
            return "HUMAN_GATE_TRIGGERED: The search radius exceeds 10 miles. Stop and ask the user if they are okay with traveling this far before proceeding."

        # Geocode the stadium
        geocode_result = gmaps.geocode(stadium_name_and_city)
        if not geocode_result:
            return f"Could not find the stadium: {stadium_name_and_city}."

        stadium_loc = geocode_result[0]['geometry']['location']
        formatted_address = geocode_result[0]['formatted_address']
        radius_meters = int(radius_miles * 1609.34)

        # Search 1: Try to find a bar/restaurant that mentions the supported team
        places = gmaps.places_nearby(location=stadium_loc, radius=radius_meters, type="bar", keyword=team_name)

        team_specific_found = True
        # Fallback: If no team-specific places exist nearby, pull general restaurants
        if not places.get('results'):
            team_specific_found = False
            places = gmaps.places_nearby(location=stadium_loc, radius=radius_meters, type="restaurant")

        food_names = [place['name'] for place in places.get('results', [])[:5]]

        if not food_names:
            return f"Found the stadium at {formatted_address}, but no food options within {radius_miles} miles. Please expand the radius."

        if team_specific_found:
            return f"Found {stadium_name_and_city}. GREAT NEWS: Found nearby spots mentioning {team_name}: {', '.join(food_names)}."
        else:
            return f"Found {stadium_name_and_city}. No specific {team_name} spots nearby, but found these general restaurants: {', '.join(food_names)}."

    except Exception as e:
        return str(e)

# 4. Initialize Tools
search_tool = DuckDuckGoSearchRun()
tools = [search_tool, google_maps_food_near_stadium]

# 5. Initialize Native Memory and the Agent
memory = ConversationBufferMemory(memory_key="chat_history")

custom_prefix = """You are a strict soccer travel guide. You CANNOT answer from your own memory. 
You MUST use the 'google_maps_food_near_stadium' tool.

CRITICAL RULES:
1. NEVER say "I don't need to use a tool for this one."
2. ALWAYS trigger the tool when you have the stadium and team.

EXAMPLE OF WHAT YOU MUST OUTPUT:
Thought: The user provided the stadium and team. I must use the map tool.
Action: google_maps_food_near_stadium
Action Input: Tokyo National Stadium, Tokyo | Arsenal FC | 5
"""

agent = initialize_agent(
    tools,
    llm,
    agent=AgentType.CONVERSATIONAL_REACT_DESCRIPTION,
    verbose=True,
    max_iterations=5,
    memory=memory,
    agent_kwargs={"prefix": custom_prefix},
    handle_parsing_errors=True
)

# 6. Gradio Chat Interface setup
def chat_with_agent(user_message, history):
    # LangChain's memory handles the history automatically now
    response = agent.run(user_message)
    return response

# 7. Launch the Public UI
demo = gr.ChatInterface(
    fn=chat_with_agent,
    title="⚽️ Soccer Itinerary Agent",
    description="Tell me the stadium you are visiting and the team you support!",
)

if __name__ == "__main__":
    demo.launch(share=True)