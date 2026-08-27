from fastapi import FastAPI, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from typing import List, Dict, Optional, Union
import uvicorn
import json
import os

from ollama_api import OllamaClient, OllamaClientError, OllamaModelManager

app = FastAPI(title="Ollama Local Model API", version="2.0.0")

_client: Optional[OllamaClient] = None


class GenerateRequest(BaseModel):
    prompt: str
    model: Optional[str] = None
    options: Optional[Dict] = None
    system: Optional[str] = None
    template: Optional[str] = None
    context: Optional[List[int]] = None
    format: Optional[str] = None
    stream: bool = False
    raw: bool = False
    keep_alive: Optional[Union[int, str]] = None


class ChatRequest(BaseModel):
    messages: List[Dict[str, str]]
    model: Optional[str] = None
    options: Optional[Dict] = None
    template: Optional[str] = None
    format: Optional[str] = None
    stream: bool = False
    keep_alive: Optional[Union[int, str]] = None


class LoadRequest(BaseModel):
    model: str


class SwitchModelRequest(BaseModel):
    model: str
    unload_previous: bool = True


class SetModelDirectoryRequest(BaseModel):
    model_directory: str


def get_client() -> OllamaClient:
    global _client
    if _client is not None:
        return _client
    try:
        from config import config
        ollama_cfg = config.get("ollama", {})
        model_dir = ollama_cfg.get("model_directory", "")
        if model_dir and os.path.exists(model_dir):
            _client = OllamaClient(
                host=ollama_cfg.get("host", "localhost"),
                port=ollama_cfg.get("port", 11434),
                timeout=ollama_cfg.get("timeout", 60),
                model_directory=model_dir
            )
        else:
            _client = OllamaClient(
                host=ollama_cfg.get("host", "localhost"),
                port=ollama_cfg.get("port", 11434),
                timeout=ollama_cfg.get("timeout", 60)
            )
        return _client
    except Exception:
        _client = OllamaClient()
        return _client


def reset_client():
    global _client
    _client = None


@app.get("/api/ollama/status")
async def get_status():
    try:
        client = get_client()
        status = client.get_status()
        if client._model_manager:
            status["model_manager"] = {
                "available_count": len(client._model_manager.get_available_models()),
                "loaded": list(client._model_manager.get_loaded_models()),
                "active": client._model_manager.get_active_model(),
            }
        return {"status": "success", "data": status}
    except OllamaClientError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/ollama/models")
async def list_models():
    try:
        client = get_client()
        models = client.list_models()
        return {"status": "success", "data": models}
    except OllamaClientError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/ollama/models/active")
async def get_active_model():
    try:
        client = get_client()
        return {"status": "success", "data": {"active_model": client.get_active_model()}}
    except OllamaClientError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ollama/models/load")
async def load_model(request: LoadRequest):
    try:
        client = get_client()
        result = client.load_model(request.model)
        return {"status": "success", "data": result}
    except (OllamaClientError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/ollama/models/unload")
async def unload_model(request: LoadRequest):
    try:
        client = get_client()
        result = client.unload_model(request.model)
        return {"status": "success", "data": result}
    except (OllamaClientError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/ollama/models/switch")
async def switch_model(request: SwitchModelRequest):
    try:
        client = get_client()
        result = client.switch_model(request.model, request.unload_previous)
        return {"status": "success", "data": result}
    except (OllamaClientError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/ollama/models/refresh")
async def refresh_models():
    try:
        client = get_client()
        if client._model_manager:
            models = client._model_manager.refresh()
            return {"status": "success", "data": models}
        else:
            models = client.list_models()
            return {"status": "success", "data": models}
    except OllamaClientError as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ollama/config/model_directory")
async def set_model_directory(request: SetModelDirectoryRequest):
    global _client
    if not os.path.exists(request.model_directory):
        raise HTTPException(status_code=400, detail=f"目录不存在: {request.model_directory}")
    try:
        from config import config
        config.set("ollama.model_directory", request.model_directory)
        config.save()
        os.environ["OLLAMA_MODELS"] = request.model_directory
        reset_client()
        client = get_client()
        return {
            "status": "success",
            "data": {
                "model_directory": request.model_directory,
                "detected_models": len(client.list_models()),
            }
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/ollama/generate")
async def generate(request: GenerateRequest):
    try:
        client = get_client()
        if request.stream:
            def stream_generator():
                try:
                    for chunk in client.generate(
                        prompt=request.prompt, model=request.model,
                        options=request.options, system=request.system,
                        template=request.template, context=request.context,
                        format=request.format, stream=True,
                        raw=request.raw, keep_alive=request.keep_alive,
                    ):
                        yield f"data: {chunk}\n\n"
                except OllamaClientError as e:
                    error_json = json.dumps({"error": str(e)})
                    yield f"data: {error_json}\n\n"
            return StreamingResponse(stream_generator(), media_type="text/event-stream")
        else:
            result = client.generate(
                prompt=request.prompt, model=request.model,
                options=request.options, system=request.system,
                template=request.template, context=request.context,
                format=request.format, stream=False,
                raw=request.raw, keep_alive=request.keep_alive,
            )
            return {"status": "success", "data": result}
    except (OllamaClientError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/api/ollama/chat")
async def chat(request: ChatRequest):
    try:
        client = get_client()
        if request.stream:
            def stream_generator():
                try:
                    for chunk in client.chat(
                        messages=request.messages, model=request.model,
                        options=request.options, template=request.template,
                        format=request.format, stream=True,
                        keep_alive=request.keep_alive,
                    ):
                        yield f"data: {chunk}\n\n"
                except OllamaClientError as e:
                    error_json = json.dumps({"error": str(e)})
                    yield f"data: {error_json}\n\n"
            return StreamingResponse(stream_generator(), media_type="text/event-stream")
        else:
            result = client.chat(
                messages=request.messages, model=request.model,
                options=request.options, template=request.template,
                format=request.format, stream=False,
                keep_alive=request.keep_alive,
            )
            return {"status": "success", "data": result}
    except (OllamaClientError, ValueError) as e:
        raise HTTPException(status_code=400, detail=str(e))


if __name__ == "__main__":
    uvicorn.run("ollama_server:app", host="127.0.0.1", port=8000, reload=True)
