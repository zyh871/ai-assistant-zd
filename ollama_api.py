import requests
import logging
import json
import os
import threading
import time
import socket
from typing import List, Dict, Optional, Iterator, Union, Callable

logger = logging.getLogger("OllamaAPI")


def check_port(host: str, port: int, timeout: float = 2.0) -> bool:
    """检查本地端口是否可达（不依赖 HTTP，直接用 socket）"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except (socket.error, ConnectionRefusedError, OSError):
        return False


def get_local_host_candidates() -> list:
    """获取本地连接候选地址列表（IPv4 优先）"""
    return ["127.0.0.1", "localhost"]


class OllamaClientError(Exception):
    pass


class OllamaModelManager:
    """模型管理器：负责模型目录扫描、加载/卸载、状态追踪"""

    def __init__(self, model_directory: str):
        self.model_directory = model_directory
        self._active_model: Optional[str] = None
        self._available_models: List[Dict] = []
        self._loaded_models: set = set()
        self._lock = threading.Lock()
        self._detect_models()

    def _detect_models(self):
        """扫描模型目录，自动检测可用模型"""
        self._available_models = []
        manifests_dir = os.path.join(self.model_directory, "manifests")
        if not os.path.exists(manifests_dir):
            logger.warning(f"模型目录不存在: {self.model_directory}")
            return

        try:
            for root, dirs, files in os.walk(manifests_dir):
                for filename in files:
                    manifest_path = os.path.join(root, filename)
                    model_name = self._resolve_model_name(manifest_path, manifests_dir)
                    if model_name:
                        model_info = self._parse_manifest(manifest_path, model_name)
                        if model_info:
                            self._available_models.append(model_info)
            logger.info(f"检测到 {len(self._available_models)} 个本地模型")
        except Exception as e:
            logger.error(f"扫描模型目录失败: {e}")

    def _resolve_model_name(self, manifest_path: str, manifests_dir: str) -> Optional[str]:
        """将 manifest 路径解析为模型名 (如 qwen3.5:4b 或 namespace/model:tag)

        保留命名空间，但对 library 命名空间省略，以与 Ollama API 返回名一致。
        """
        try:
            rel = os.path.relpath(manifest_path, manifests_dir)
            parts = rel.replace('\\', '/').split('/')
            if len(parts) < 2:
                return None
            tag = parts[-1]
            middle = parts[1:-1]  # 跳过 registry，取 namespace/model 部分
            if not middle:
                return None
            if middle[0] == 'library':
                middle = middle[1:]
            if not middle:
                return None
            name = '/'.join(middle)
            return f"{name}:{tag}"
        except Exception:
            pass
        return None

    def _parse_manifest(self, manifest_path: str, model_name: str) -> Optional[Dict]:
        """解析 manifest 文件获取模型信息"""
        try:
            with open(manifest_path, 'r', encoding='utf-8') as f:
                manifest = json.load(f)
            layers = manifest.get("layers", [])
            size_bytes = sum(layer.get("size", 0) for layer in layers)
            size_gb = round(size_bytes / (1024**3), 2)
            model_info = {
                "name": model_name,
                "size": f"{size_gb}GB",
                "size_bytes": size_bytes,
                "schema_version": manifest.get("schemaVersion", 0),
                "loaded": model_name in self._loaded_models,
            }
            logger.debug(f"解析模型 {model_name}: {model_info}")
            return model_info
        except json.JSONDecodeError as e:
            logger.error(f"manifest 解析失败 {manifest_path}: {e}")
            return None
        except Exception as e:
            logger.error(f"读取 manifest 失败 {manifest_path}: {e}")
            return None

    def refresh(self):
        """刷新模型列表"""
        with self._lock:
            self._detect_models()
        return self._available_models

    def get_available_models(self) -> List[Dict]:
        """获取所有可用模型"""
        return self._available_models.copy()

    def get_active_model(self) -> Optional[str]:
        """获取当前活动模型"""
        return self._active_model

    def set_active_model(self, model_name: str):
        """设置活动模型"""
        self._active_model = model_name

    def get_loaded_models(self) -> set:
        """获取已加载模型集合"""
        return self._loaded_models.copy()

    def mark_loaded(self, model_name: str):
        """标记模型为已加载"""
        self._loaded_models.add(model_name)
        for m in self._available_models:
            if m["name"] == model_name:
                m["loaded"] = True

    def mark_unloaded(self, model_name: str):
        """标记模型为已卸载"""
        self._loaded_models.discard(model_name)
        for m in self._available_models:
            if m["name"] == model_name:
                m["loaded"] = False

    def validate_model_exists(self, model_name: str) -> bool:
        """验证模型是否存在于本地目录"""
        return any(m["name"] == model_name for m in self._available_models)

    def get_model_info(self, model_name: str) -> Optional[Dict]:
        """获取指定模型的详细信息"""
        for m in self._available_models:
            if m["name"] == model_name:
                return m
        return None


class OllamaClient:
    """与 Ollama 本地服务交互的 API 客户端，支持模型目录管理和自动重连"""

    def __init__(self, host: str = "127.0.0.1", port: int = 11434,
                 timeout: int = 60, model_directory: Optional[str] = None,
                 max_retries: int = 2):
        self.host = host
        self.port = port
        self.timeout = timeout
        self.max_retries = max_retries
        self.version: Optional[str] = None
        self._active_model: Optional[str] = None
        self._model_manager: Optional[OllamaModelManager] = None
        self._model_dir = model_directory
        self._resolved_host = host
        self._connection_healthy = True

        if model_directory:
            os.environ["OLLAMA_MODELS"] = model_directory
            self._model_manager = OllamaModelManager(model_directory)
            logger.info(f"模型目录: {model_directory}, 已加载 env OLLAMA_MODELS")

        self._resolve_best_host()
        self._check_service()

    @property
    def base_url(self) -> str:
        return f"http://{self._resolved_host}:{self.port}"

    def _resolve_best_host(self):
        """自动检测最可用的本地主机地址"""
        candidates = [self.host] + get_local_host_candidates()
        for candidate in candidates:
            if check_port(candidate, self.port, timeout=1.5):
                if candidate != self._resolved_host:
                    logger.info(f"切换到可用主机: {candidate}:{self.port}")
                    self._resolved_host = candidate
                self._connection_healthy = True
                return
        logger.warning(f"无法连接到 Ollama 服务 ({self.host}:{self.port})，已尝试 {len(candidates)} 个地址")
        self._connection_healthy = False

    def _check_service(self):
        try:
            url = f"{self.base_url}/api/version"
            response = self._request("GET", url)
            self.version = response.get("version", "unknown")
            self._connection_healthy = True
            logger.info(f"Ollama 服务已连接，版本: {self.version}")
        except OllamaClientError:
            self._connection_healthy = False
            self._resolve_best_host()
            if self._connection_healthy:
                try:
                    url = f"{self.base_url}/api/version"
                    response = self._request("GET", url)
                    self.version = response.get("version", "unknown")
                    logger.info(f"Ollama 服务重连成功，版本: {self.version}")
                except Exception as e:
                    logger.warning(f"无法连接 Ollama 服务: {e}")
                    logger.warning("请确保 Ollama 服务已启动 (运行: ollama serve)")
            else:
                logger.warning(f"无法连接 Ollama 服务 ({self.host}:{self.port})")
                logger.warning("请确保 Ollama 服务已启动 (运行: ollama serve)")

    def is_service_available(self) -> bool:
        """检查 Ollama 服务是否可用"""
        if not check_port(self._resolved_host, self.port, timeout=1.0):
            if not self._connection_healthy:
                self._resolve_best_host()
            if not check_port(self._resolved_host, self.port, timeout=1.0):
                return False
        try:
            url = f"{self.base_url}/api/version"
            self._request("GET", url)
            self._connection_healthy = True
            return True
        except OllamaClientError:
            self._connection_healthy = False
            self._resolve_best_host()
            return check_port(self._resolved_host, self.port, timeout=1.0)

    def _request(self, method, url, json_data=None, stream=False):
        headers = {"Content-Type": "application/json"}
        last_error = None

        for attempt in range(self.max_retries + 1):
            try:
                current_url = url
                if attempt > 0:
                    logger.info(f"重试第 {attempt} 次...")
                    self._resolve_best_host()
                    current_url = url.replace(
                        f"http://{self.host}:{self.port}",
                        f"http://{self._resolved_host}:{self.port}"
                    )

                logger.debug(f"请求: {method} {current_url} | 参数: {json_data}")
                response = requests.request(
                    method, current_url, json=json_data, headers=headers,
                    timeout=self.timeout, stream=stream
                )
                if not response.ok:
                    error_detail = self._parse_error(response)
                    raise OllamaClientError(
                        f"请求失败 [{response.status_code}]: {error_detail}"
                    )
                logger.debug(f"响应: {response.status_code}")
                self._connection_healthy = True
                if stream:
                    return response
                return response.json()
            except requests.Timeout:
                raise OllamaClientError(f"请求超时: 超过 {self.timeout} 秒未响应")
            except requests.ConnectionError as e:
                last_error = OllamaClientError(
                    f"连接失败: 无法连接到 Ollama 服务 (尝试 {self._resolved_host}:{self.port})"
                )
                self._connection_healthy = False
                if attempt < self.max_retries:
                    time.sleep(0.5)
                    continue
                raise last_error
            except requests.RequestException as e:
                raise OllamaClientError(f"网络请求异常: {str(e)}")
            except OllamaClientError:
                raise

        raise last_error

    def _parse_error(self, response):
        try:
            error_data = response.json()
            return error_data.get("error", response.text)
        except ValueError:
            return response.text

    def list_models(self):
        """查询模型列表：优先返回本地目录扫描结果，若连接服务则合并远程结果"""
        local_models = []
        if self._model_manager:
            local_models = self._model_manager.get_available_models()

        try:
            url = f"{self.base_url}/api/tags"
            response = self._request("GET", url)
            remote_models = response.get("models", [])
            if self._model_manager:
                local_names = {m["name"] for m in local_models}
                for rm in remote_models:
                    if rm.get("name", "") not in local_names:
                        local_models.append({
                            "name": rm.get("name", "unknown"),
                            "size": rm.get("size", 0),
                            "loaded": rm.get("name", "") in self._model_manager.get_loaded_models(),
                        })
            logger.info(f"模型列表: {len(local_models)} 个")
            return local_models
        except OllamaClientError:
            if local_models:
                return local_models
            raise

    def load_model(self, model_name):
        """加载模型到内存"""
        if not model_name or not isinstance(model_name, str):
            raise ValueError("model_name 必须是非空字符串")

        if self._model_manager and not self._model_manager.validate_model_exists(model_name):
            raise OllamaClientError(f"模型 {model_name} 不存在于本地目录 {self._model_dir}")

        logger.info(f"加载模型 {model_name}...")
        result = self.generate(
            prompt=" ",
            model=model_name,
            keep_alive=-1,
            stream=False
        )
        self._active_model = model_name
        if self._model_manager:
            self._model_manager.mark_loaded(model_name)
        logger.info(f"模型 {model_name} 加载成功")
        return result

    def unload_model(self, model_name):
        """卸载模型"""
        if not model_name or not isinstance(model_name, str):
            raise ValueError("model_name 必须是非空字符串")

        logger.info(f"卸载模型 {model_name}...")
        result = self.generate(
            prompt=" ",
            model=model_name,
            keep_alive=0,
            stream=False
        )
        if self._active_model == model_name:
            self._active_model = None
        if self._model_manager:
            self._model_manager.mark_unloaded(model_name)
        logger.info(f"模型 {model_name} 卸载成功")
        return result

    def switch_model(self, new_model: str, unload_previous: bool = True):
        """切换模型：卸载旧模型，加载新模型"""
        if not new_model or not isinstance(new_model, str):
            raise ValueError("new_model 必须是非空字符串")

        prev_model = self._active_model
        if prev_model and prev_model != new_model and unload_previous:
            try:
                self.unload_model(prev_model)
            except OllamaClientError as e:
                logger.warning(f"卸载旧模型 {prev_model} 时出错，继续加载新模型: {e}")

        try:
            result = self.load_model(new_model)
            return {
                "previous_model": prev_model,
                "current_model": new_model,
                "action": "switched",
                "result": result
            }
        except OllamaClientError:
            if prev_model:
                try:
                    self.load_model(prev_model)
                except Exception:
                    pass
            raise

    def get_active_model(self):
        return self._active_model

    def get_model_manager(self):
        return self._model_manager

    def generate(self, prompt, model=None, options=None, system=None,
                 template=None, context=None, format=None, stream=False,
                 raw=False, keep_alive=None, think=None):
        if not prompt or not isinstance(prompt, str):
            raise ValueError("prompt 必须是非空字符串")

        payload = {"prompt": prompt, "stream": stream}
        effective_model = model or self._active_model
        if effective_model:
            payload["model"] = effective_model
        if options:
            payload["options"] = options
        if system:
            payload["system"] = system
        if template:
            payload["template"] = template
        if context:
            payload["context"] = context
        if format:
            payload["format"] = format
        if raw:
            payload["raw"] = raw
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if think is not None:
            payload["think"] = think

        url = f"{self.base_url}/api/generate"
        if stream:
            return self._stream_request(url, payload)
        return self._request("POST", url, json_data=payload)

    def chat(self, messages, model=None, options=None, template=None,
             format=None, stream=False, keep_alive=None, think=None):
        if not isinstance(messages, list) or len(messages) == 0:
            raise ValueError("messages 必须是非空列表")
        for msg in messages:
            if not isinstance(msg, dict) or "role" not in msg or "content" not in msg:
                raise ValueError("每条消息必须包含 role 和 content 字段")

        payload = {"messages": messages, "stream": stream}
        effective_model = model or self._active_model
        if effective_model:
            payload["model"] = effective_model
        if options:
            payload["options"] = options
        if template:
            payload["template"] = template
        if format:
            payload["format"] = format
        if keep_alive is not None:
            payload["keep_alive"] = keep_alive
        if think is not None:
            payload["think"] = think

        url = f"{self.base_url}/api/chat"
        if stream:
            return self._stream_request(url, payload)
        return self._request("POST", url, json_data=payload)

    def _stream_request(self, url, payload):
        response = self._request("POST", url, json_data=payload, stream=True)
        try:
            for line in response.iter_lines():
                if line:
                    yield line.decode("utf-8")
        finally:
            response.close()

    def get_status(self):
        return {
            "base_url": self.base_url,
            "version": self.version,
            "timeout": self.timeout,
            "active_model": self._active_model,
            "model_directory": self._model_dir,
            "available_models_count": len(self._model_manager.get_available_models()) if self._model_manager else 0,
            "loaded_models": list(self._model_manager.get_loaded_models()) if self._model_manager else [],
        }
