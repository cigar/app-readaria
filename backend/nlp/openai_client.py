"""
OpenAI-compatible LLM Client with Automatic Fallback
支持本地 oMLX / Ollama（主链路，如 Qwen4-35B-A3B ciga-chat）+ 云端自动回退（Cloudflare Workers AI / OpenRouter）。
当主接口超时、断连、限流或返回 5xx 时，自动无缝切换至备用接口。
"""

import json
import logging
import re
from typing import Any, Dict, Optional

import httpx
from openai import APIConnectionError, APIStatusError, APITimeoutError, OpenAI, RateLimitError

from core.config.settings import settings

logger = logging.getLogger(__name__)

# Default model follows settings.openai_model
DEFAULT_MODEL = settings.openai_model or "ciga-chat"

# 新一代模型（gpt-5*/gpt-6*/o 系列）的 chat completions 限制：
# - 不支持 max_tokens，必须用 max_completion_tokens
# - temperature 只支持默认值 1，传其他值报 400
_RESTRICTED_MODEL_PREFIXES = ("gpt-5", "gpt-6", "o1", "o3", "o4", "kimi")

# Qwen3/Qwen4/oMLX 推理模型默认会消耗 reasoning_tokens，结构化输出场景需显式关闭思考模式以防截断并提速
_THINKING_TOGGLE_PREFIXES = ("ciga-", "qwen3", "qwen4")


def _supports_thinking_toggle(model: str) -> bool:
    model_id = (model or "").rsplit("/", 1)[-1].lower()
    return model_id.startswith(_THINKING_TOGGLE_PREFIXES)


def _resolve_primary_model(requested_model: Optional[str]) -> str:
    configured = (settings.openai_model or "").strip()
    if not requested_model:
        return configured or DEFAULT_MODEL
    # 若调用方硬编码了旧默认模型名（如 kimi-for-coding / gpt-4o-mini），自动对齐到当前配置的模型
    if configured and requested_model in ("kimi-for-coding", "gpt-4o-mini", "gpt-6-luna"):
        return configured
    return requested_model


def _build_completion_params(
    model: str,
    temperature: float,
    max_tokens: int,
    extra: dict,
) -> dict:
    """按模型能力构造请求参数，兼容新旧两代 OpenAI 模型及 oMLX/Qwen 推理开关。"""
    extra = dict(extra)
    extra.pop("max_tokens", None)
    extra.pop("max_completion_tokens", None)
    disable_thinking = extra.pop("disable_thinking", False)

    model_id = model.rsplit("/", 1)[-1]
    params = {"model": model, **extra}
    if model_id.startswith(_RESTRICTED_MODEL_PREFIXES):
        params["max_completion_tokens"] = max_tokens
        if temperature != 1:
            logger.debug(f"{model} 仅支持默认 temperature=1，忽略 temperature={temperature}")
    else:
        params["temperature"] = temperature
        params["max_tokens"] = max_tokens

    if disable_thinking and _supports_thinking_toggle(model):
        extra_body = dict(params.get("extra_body") or {})
        ctk = dict(extra_body.get("chat_template_kwargs") or {})
        ctk.setdefault("enable_thinking", False)
        extra_body["chat_template_kwargs"] = ctk
        params["extra_body"] = extra_body

    return params


def parse_llm_json(content: str) -> Optional[Dict[str, Any]]:
    """健壮解析 LLM 返回的 JSON（自动剥离 <think> 思考块与 Markdown 代码围栏）。"""
    if not content:
        return None
    cleaned = re.sub(r"<think>.*?</think>", "", content, flags=re.DOTALL).strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned).strip()
    try:
        parsed = json.loads(cleaned)
        return parsed if isinstance(parsed, dict) else None
    except Exception:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                parsed = json.loads(match.group(0))
                return parsed if isinstance(parsed, dict) else None
            except Exception:
                return None
        return None


def get_primary_client() -> OpenAI:
    return OpenAI(
        api_key=settings.openai_api_key,
        base_url=settings.openai_base_url,
        timeout=httpx.Timeout(connect=5.0, read=60.0, write=15.0, pool=5.0),
    )


def get_fallback_client() -> Optional[OpenAI]:
    if not settings.openrouter_api_key or not settings.openrouter_base_url:
        return None
    return OpenAI(
        api_key=settings.openrouter_api_key,
        base_url=settings.openrouter_base_url,
        timeout=httpx.Timeout(connect=8.0, read=45.0, write=15.0, pool=5.0),
    )


def chat_completion_with_fallback(
    *,
    messages: list,
    model: Optional[str] = None,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    **kwargs,
):
    """
    同步 chat completion：优先调用主 LLM（如局域网 oMLX ciga-chat），
    当遇到连接失败、超时、限流(429/402)或服务端 5xx 时，自动回退至备用 LLM（Cloudflare / OpenRouter）。
    """
    primary_model = _resolve_primary_model(model)
    primary = get_primary_client()
    try:
        return primary.chat.completions.create(
            messages=messages,
            **_build_completion_params(primary_model, temperature, max_tokens, kwargs),
        )
    except (RateLimitError, APIConnectionError, APITimeoutError, APIStatusError) as e:
        if isinstance(e, APIStatusError) and e.status_code not in (402, 408, 429, 500, 502, 503, 504):
            raise

        fallback = get_fallback_client()
        if not fallback:
            logger.error("主 LLM 调用失败且未配置备用 LLM fallback: %s", e)
            raise

        fallback_model = settings.openrouter_model
        logger.warning("主 LLM (%s) 不可用，自动切换至备用 LLM (%s): %s", primary_model, fallback_model, e)
        return fallback.chat.completions.create(
            messages=messages,
            **_build_completion_params(fallback_model, temperature, max_tokens, kwargs),
        )


def call_llm_json(
    prompt: str,
    *,
    max_tokens: int = 1200,
    temperature: float = 0.2,
) -> Optional[Dict[str, Any]]:
    """
    统一 JSON 结构化调用入口（供句法精讲、查词、批量翻译使用）：
    - Tier 0: 主 LLM（OPENAI_BASE_URL / OPENAI_MODEL，对 Qwen/oMLX 自动关闭 thinking 防止截断）
    - Tier 1: 备用 LLM（OPENROUTER_BASE_URL / OPENROUTER_MODEL，主节点休眠或超时时自动接管）
    """
    candidates = []
    primary_url = (settings.openai_base_url or "").strip().rstrip("/")
    primary_key = (settings.openai_api_key or "").strip()
    primary_model = (settings.openai_model or "").strip() or DEFAULT_MODEL
    if primary_url and primary_key:
        candidates.append((primary_url, primary_key, primary_model, 4.0, 35.0))

    fb_url = (settings.openrouter_base_url or "").strip().rstrip("/")
    fb_key = (settings.openrouter_api_key or "").strip()
    fb_model = (settings.openrouter_model or "").strip()
    if fb_url and fb_key and fb_model:
        candidates.append((fb_url, fb_key, fb_model, 6.0, 25.0))

    for base_url, api_key, model_name, connect_s, read_s in candidates:
        endpoint = base_url if base_url.endswith("/chat/completions") else f"{base_url}/chat/completions"
        payload: Dict[str, Any] = {
            "model": model_name,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if _supports_thinking_toggle(model_name):
            payload["chat_template_kwargs"] = {"enable_thinking": False}

        try:
            timeout = httpx.Timeout(connect=connect_s, read=read_s, write=10.0, pool=5.0)
            with httpx.Client(timeout=timeout) as client:
                resp = client.post(
                    endpoint,
                    headers={
                        "Authorization": f"Bearer {api_key}",
                        "Content-Type": "application/json",
                        "User-Agent": "Mozilla/5.0 Readaria/1.0",
                    },
                    json=payload,
                )
            if resp.status_code == 200:
                body = resp.json()
                content = (
                    ((body.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
                ).strip()
                parsed = parse_llm_json(content)
                if parsed:
                    return parsed
                logger.warning("LLM (%s) returned non-JSON content (len=%d)", model_name, len(content))
            else:
                logger.warning("LLM (%s) HTTP %s: %s", model_name, resp.status_code, resp.text[:200])
        except Exception as exc:
            logger.warning("LLM (%s @ %s) call failed: %s", model_name, base_url, exc)

    return None


def get_chat_llm_with_fallback():
    """
    返回带 fallback 的 LangChain ChatOpenAI。
    主 LLM 失败时自动切换到备用 LLM（Cloudflare / OpenRouter）。
    """
    from langchain_openai import ChatOpenAI

    primary_kwargs = {}
    if _supports_thinking_toggle(settings.openai_model):
        primary_kwargs["extra_body"] = {"chat_template_kwargs": {"enable_thinking": False}}

    primary_llm = ChatOpenAI(
        api_key=settings.openai_api_key,
        model=settings.openai_model,
        base_url=settings.openai_base_url,
        model_kwargs=primary_kwargs,
    )

    if not settings.openrouter_api_key or not settings.openrouter_base_url:
        return primary_llm

    fallback_llm = ChatOpenAI(
        api_key=settings.openrouter_api_key,
        model=settings.openrouter_model,
        base_url=settings.openrouter_base_url,
    )

    return primary_llm.with_fallbacks([fallback_llm])
