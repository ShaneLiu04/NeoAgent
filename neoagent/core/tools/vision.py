"""Vision/image analysis tool using multimodal LLM capabilities.

CyberClaw has no vision support — this tool enables image analysis
when the underlying model supports it (GPT-4o, Claude Sonnet/Opus, Gemini).
"""

from __future__ import annotations

import base64
from pathlib import Path

from ..config import get_config
from ..security import Capability
from .base import RiskLevel, neoagent_tool
from .fileops import _resolve_safe

#: 5 MB after base64 encoding (4/3 overhead), checked *before* the file is read.
MAX_IMAGE_BYTES = 3_750_000
_EXT_TO_MIME = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}


def _encode_image(image_path: str) -> tuple[str, str]:
    """Read and base64-encode a workspace image. Returns (base64_string, mime_type).

    Confined to the workspace like every other FILESYSTEM_READ tool: the bytes are uploaded
    to the LLM provider, so an unconfined path would exfiltrate ``~/.ssh/id_rsa``.
    """
    path: Path = _resolve_safe(image_path, must_exist=True)
    mime = _EXT_TO_MIME.get(path.suffix.lower())
    if mime is None or not path.is_file():
        raise ValueError(f"Not a supported image file: {image_path}")
    if path.stat().st_size > MAX_IMAGE_BYTES:
        raise ValueError("Image too large. Max 5MB after base64 encoding.")
    return base64.b64encode(path.read_bytes()).decode("utf-8"), mime


@neoagent_tool(
    name="analyze_image",
    description="Analyze an image file using the current multimodal LLM. Describe contents, extract text, or answer questions about the image.",
    capabilities=Capability.FILESYSTEM_READ,
    risk_level=RiskLevel.LOW,
    timeout_seconds=60.0,
    tags=["vision", "image", "multimodal"],
)
async def analyze_image(image_path: str, question: str = "Describe this image in detail.") -> str:
    """Analyze an image using the LLM's vision capabilities.

    Args:
        image_path: Path to the image file (PNG, JPG, GIF, WebP, BMP)
        question: What to ask about the image
    """
    try:
        encoded, mime = _encode_image(image_path)
    except (FileNotFoundError, PermissionError, ValueError) as e:
        return f"Error: {e}"
    except OSError as e:
        return f"Failed to read image: {e}"

    data_url = f"data:{mime};base64,{encoded}"

    # Create multimodal message
    from langchain_core.messages import HumanMessage

    msg = HumanMessage(content=[
        {"type": "text", "text": question},
        {"type": "image_url", "image_url": {"url": data_url}},
    ])

    from ..provider import get_provider

    cfg = get_config()
    llm = get_provider()
    try:
        response = await llm.ainvoke([msg])
        return response.content if hasattr(response, "content") else str(response)
    except Exception as e:
        error_msg = str(e).lower()
        if "vision" in error_msg or "multimodal" in error_msg or "image" in error_msg:
            return (
                f"The current model ({cfg.llm.default_model}) does not support image analysis.\n"
                "Use a multimodal model like: gpt-4o, claude-sonnet-4-6, claude-opus-4-7, or gemini-2.0-flash."
            )
        return f"Analysis failed: {e}"
