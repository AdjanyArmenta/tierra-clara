import google.genai as genai


class GeminiEmbeddingClient:
    def __init__(self, client: genai.Client) -> None:
        self._client = client

    async def embed(self, text: str) -> list[float]:
        response = await self._client.aio.models.embed_content(
            model="text-embedding-004",
            contents=text,
        )
        return list(response.embeddings[0].values)
