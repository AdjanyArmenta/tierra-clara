import os
from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_toolset import MCPToolset
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from mcp import StdioServerParameters

# El connection string viene del .env (cargado por ADK automáticamente)
MONGODB_CONNECTION_STRING = os.environ["MONGODB_URI"]

mongodb_toolset = MCPToolset(
    connection_params=StdioConnectionParams(
        server_params=StdioServerParameters(
            command="npx",
            args=["-y", "mongodb-mcp-server@latest", "--readOnly"],
            env={"MDB_MCP_CONNECTION_STRING": MONGODB_CONNECTION_STRING},
        ),
        timeout=60,
    ),
)

root_agent = LlmAgent(
    model="gemini-2.5-flash",
    name="tierra_clara_spike",
    instruction=(
        "You are a database assistant for the Tierra Clara project. "
        "Use the MongoDB tools to answer questions about the user's "
        "databases and collections. When asked what's in the database, "
        "list the available databases and collections you find."
    ),
    tools=[mongodb_toolset],
)