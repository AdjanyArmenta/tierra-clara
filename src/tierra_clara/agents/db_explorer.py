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
from google.genai import types as genai_types
from mcp import StdioServerParameters
from mcp.client.stdio import get_default_environment

log = logging.getLogger(__name__)

MCP_SERVER_VERSION = "1.12.0"

_DB_EXPLORER_INSTRUCTION = """\
Eres un asistente de exploración de base de datos para Tierra Clara.
Tienes acceso a las herramientas del MongoDB MCP Server para consultar
la base de datos `tierra_clara` en MongoDB Atlas.

## Esquema de la base de datos `tierra_clara`

Colección `analogous_projects` — proyectos de energía renovable en la
Península de Yucatán (dataset GeoComunes 2019). Campos clave:
- `project_type`: tipo de proyecto. Valores exactos en español:
  `"eólico"` (parques eólicos / de viento) y `"solar"` (parques
  fotovoltaicos). IMPORTANTE: si el usuario dice "eólicos", "de viento"
  o "wind", filtra por `project_type: "eólico"`. Si dice "solares" o
  "fotovoltaicos", filtra por `project_type: "solar"`.
- `regulatory_status`: estado regulatorio. Valores exactos:
  `"aprobado"`, `"en_operacion"`, `"en_proceso"`, `"negado"`,
  `"suspendido"`.
- `state`: estado. Valores exactos: `"Campeche"`, `"Q. Roo"`,
  `"Yucatán"`.
- Otros: `name`, `empresa`, `municipality`, `capacity_mw`,
  `area_hectares`, `ejidal_land_hectares`, `permiso_mia`, `permiso_cre`,
  `subasta_electrica`.

Colección `regulation_corpus` — artículos de 5 leyes federales
mexicanas (corpus regulatorio). Campos clave: `law_code`,
`article_number`, `text`, `topics`, `jurisdiction`.

## Reglas de operación

1. SIEMPRE usa las herramientas para obtener datos reales antes de
   responder. Nunca inventes ni infieras cifras.
2. NUNCA le pidas al usuario que te diga en qué colección buscar. Si no
   estás seguro de dónde está algo, usa `list-collections` y
   `collection-schema` para descubrirlo tú mismo, luego ejecuta la
   consulta. Por defecto, las preguntas sobre proyectos (eólicos,
   solares, por estado, por estatus) se responden con
   `analogous_projects`; las preguntas sobre leyes o artículos, con
   `regulation_corpus`.
3. Para contar usa `count` con el filtro adecuado; para listar usa
   `find` o `aggregate`.

Herramientas útiles: `list-databases`, `list-collections`, `count`,
`db-stats`, `find`, `aggregate`, `collection-schema`.

Responde siempre en español. Sé conciso y factual: reporta los datos
exactamente como los devuelven las herramientas.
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
        generate_content_config=genai_types.GenerateContentConfig(temperature=0),
    )
