"""所有 Agent 共用同一套 OpenAI 兼容中转配置。"""

import httpx
from langchain_core.runnables import Runnable
from langchain_openai import ChatOpenAI
from pydantic import BaseModel

from backend.config import get_settings
from backend.core.logger import get_logger

logger = get_logger(__name__)
_AGENT_TYPES = {
    "qa", "exam_subjective", "exam_code", "resume", "interview", "intent", "summarize",
}

_TIMEOUT = httpx.Timeout(120.0, connect=15.0)
_HTTP_ASYNC_CLIENT = httpx.AsyncClient(trust_env=False, timeout=_TIMEOUT)
_HTTP_SYNC_CLIENT = httpx.Client(trust_env=False, timeout=_TIMEOUT)


class LLMFactory:
    """复用不同温度、流式模式下的中转客户端。"""

    _instances: dict[tuple[str, str, float, bool], ChatOpenAI] = {}

    @classmethod
    def get_llm(
        cls, agent_type: str, temperature: float = 0, streaming: bool = False,
    ) -> ChatOpenAI:
        if agent_type not in _AGENT_TYPES:
            raise ValueError(f"未知 agent_type: {agent_type!r}")

        settings = get_settings()
        base_url = settings.openai_base_url.strip().rstrip("/")
        model = settings.openai_model.strip()
        api_key = settings.openai_api_key.strip()
        if not api_key:
            raise ValueError("请在 .env.local 中设置 OPENAI_API_KEY 后重新启动服务")
        if not base_url or not model:
            raise ValueError("请配置 OPENAI_BASE_URL 和 OPENAI_MODEL")

        key = (base_url, model, temperature, streaming)
        if key not in cls._instances:
            cls._instances[key] = ChatOpenAI(
                model=model, base_url=base_url, api_key=api_key,
                temperature=temperature, streaming=streaming,
                max_retries=0, timeout=_TIMEOUT,
                http_async_client=_HTTP_ASYNC_CLIENT,
                http_client=_HTTP_SYNC_CLIENT,
            )
            logger.info("llm_factory.model_initialized", model=model, streaming=streaming)
        return cls._instances[key]

    @classmethod
    def get_structured_llm(
        cls, agent_type: str, output_schema: type[BaseModel], temperature: float = 0,
    ) -> Runnable:
        return cls.get_llm(agent_type, temperature).with_structured_output(
            output_schema, method="function_calling",
        )

    @classmethod
    def clear_cache(cls) -> None:
        cls._instances.clear()


get_llm = LLMFactory.get_llm
get_structured_llm = LLMFactory.get_structured_llm
