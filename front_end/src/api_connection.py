from config.api_config import APIConfig
from models.api_models import (
    APIConverseRequest,
    APIResult,
)
from httpx import AsyncClient
import json


class APIConnection:
    def __init__(self):
        self.config = APIConfig()
        # Add follow_redirects=True to automatically follow redirects
        self.client = AsyncClient(follow_redirects=True)

    async def get_response(self, request: APIConverseRequest) -> APIResult:
        response = await self.client.post(
            self.config.BASE_URL + self.config.CONVERSE_ENDPOINT,
            json=request.model_dump(),
        )
        # Add error handling
        response.raise_for_status()
        return APIResult(**response.json())

    async def get_streaming_response(self, request: APIConverseRequest):
        """
        Gets a streaming response from the API.

        :param request: The API request object
        :yield: APIResult objects as they arrive
        """
        try:
            async with self.client.stream(
                "POST",
                self.config.BASE_URL + self.config.CONVERSE_ENDPOINT,
                json=request.model_dump(),
                timeout=300.0,  # Set a longer timeout (in seconds)
            ) as response:
                if response.status_code >= 400:
                    error_content = await response.aread()
                    error_text = error_content.decode("utf-8")
                    print(f"Error response: {error_text}")
                    response.raise_for_status()

                # Buffer for accumulating incomplete JSON fragments
                json_buffer = ""

                async for chunk in response.aiter_text():
                    if not chunk.strip():
                        continue

                    try:
                        # Remove the 'data:' prefix if present
                        if chunk.startswith("data:"):
                            chunk = chunk.replace("data:", "", 1).strip()

                        # Attempt to add to buffer and parse
                        json_buffer += chunk

                        try:
                            # Try to parse the accumulated JSON
                            json_data = json.loads(json_buffer)
                            # If successful, clear buffer and yield result
                            json_buffer = ""

                            # Normalise payload into APIResult shape
                            payload = {
                                "response": json_data,
                                "session_id": request.session_id,
                            }

                            yield APIResult(**payload)
                        except json.JSONDecodeError:
                            # If it's not valid JSON yet, continue accumulating
                            continue

                    except Exception as e:
                        print(f"Error processing chunk: {chunk}")
                        print(f"Exception: {str(e)}")
                        # Don't clear buffer on error, in case it's just incomplete

                # Process any remaining data in the buffer
                if json_buffer:
                    try:
                        json_data = json.loads(json_buffer)
                        payload = {
                            "response": json_data,
                            "session_id": request.session_id,
                        }
                        yield APIResult(**payload)
                    except Exception as e:
                        print(f"Error processing final buffer: {json_buffer}")
                        print(f"Exception: {str(e)}")

        except Exception as e:
            print(f"Error in streaming request: {str(e)}")
            raise

    async def create_session(self):
        response = await self.client.post(
            self.config.BASE_URL + self.config.CREATE_SESSION_ENDPOINT,
        )
        # Add error handling and return JSON directly
        response.raise_for_status()
        return response.json()

    async def get_session_history(self, session_id: str):
        response = await self.client.get(
            self.config.BASE_URL + self.config.GET_SESSION_ENDPOINT,
            params={"session_id": session_id},
        )
        # Add error handling and return JSON directly
        response.raise_for_status()
        return response.json()
