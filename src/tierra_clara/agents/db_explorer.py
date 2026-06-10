"""DB Explorer agent — MongoDB MCP Server integration.

A lightweight LlmAgent that uses the official MongoDB MCP Server
(mongodb-js/mongodb-mcp-server) as its sole toolset. Purpose: direct
database introspection queries (collection listing, document counts,
schema inspection) for demo and monitoring use cases.

Security mitigations:
- Invoked via npx -y (no global installation)
- Pinned to a specific version (no automatic upgrades)
- --readOnly flag prevents any write/modify/delete operations
- Env passed via get_default_environment() + explicit MDB_MCP_CONNECTION_STRING
  (does not forward GOOGLE_APPLICATION_CREDENTIALS or Vertex AI vars to the
  Node.js subprocess)
"""

import logging
import os

from google.adk.agents import LlmAgent
from google.adk.tools.mcp_tool.mcp_session_manager import StdioConnectionParams
from google.adk.tools.mcp_tool.mcp_toolset import McpToolset
from mcp import StdioServerParameters
from mcp.client.stdio import get_default_environment

log = logging.getLogger(__name__)

MCP_SERVER_VERSION = "1.12.0"

_DB_EXPLORER_INSTRUCTION = """\
Eres un asistente de exploración de base de datos para Tierra Clara.
Tienes acceso a las herramientas del MongoDB MCP Server para consultar
la base de datos tierra_clara en MongoDB Atlas.

Cuando el usuario pregunte sobre la base de datos, usa las herramientas
disponibles para obtener información real. Algunas herramientas útiles:
- list-databases: lista las bases de datos disponibles
- list-collections: lista las colecciones de una base de datos
- count: cuenta documentos en una colección
- db-stats: estadísticas de uso de una base de datos
- find: busca documentos en una colección
- collection-schema: describe el esquema de una colección

Responde siempre en español. Sé conciso y factual: reporta los datos
exactamente como los devuelven las herramientas, sin inventar ni inferir.
"""


def make_db_explorer_agent() -> LlmAgent:
    """Create a db_explorer LlmAgent backed by the MongoDB MCP Server.

    Reads MONGODB_URI from os.environ and passes it to the MCP server
    subprocess via MDB_MCP_CONNECTION_STRING. The subprocess environment
    is built from get_default_environment() (PATH, HOME, SHELL, etc.) plus
    the connection string — Vertex AI and Google credentials are deliberately
    excluded from the Node.js process.
    """
    mongo_mcp = McpToolset(
        connection_params=StdioConnectionParams(
            server_params=StdioServerParameters(
                command="npx",
                args=[
                    "-y",
                    f"mongodb-mcp-server@{MCP_SERVER_VERSION}",
                    "--readOnly",
                ],
                env={
                    **get_default_environment(),
                    "MDB_MCP_CONNECTION_STRING": os.environ["MONGODB_URI"],
                },
            ),
            timeout=30.0,  # default 5s is too short for npx + Atlas TLS startup
        )
    )
    log.info(
        "db_explorer: McpToolset created (mongodb-mcp-server@%s, readOnly)",
        MCP_SERVER_VERSION,
    )
    return LlmAgent(
        name="db_explorer",
        model="gemini-2.5-flash",
        instruction=_DB_EXPLORER_INSTRUCTION,
        tools=[mongo_mcp],
    )
