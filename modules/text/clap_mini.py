from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Iterable, List, Optional

import numpy as np

try:
    import torch
    from transformers import AutoModel, AutoProcessor

    _TRANSFORMERS_AVAILABLE = True
except ImportError:  # pragma: no cover - optional dependency
    _TRANSFORMERS_AVAILABLE = False


DEFAULT_MODEL_ID = "laion/clap-htsat-fused"


@dataclass
class CLAPMiniConfig:
    """설정 값 모음."""

    model_id: str = DEFAULT_MODEL_ID
    device: Optional[str] = None
    dtype: str = "float32"
    cache_dir: Optional[Path] = None
    embedding_cache_path: Optional[Path] = None
    normalize: bool = True


@dataclass
class CLAPMiniEncoder:
    """CLAP-mini 텍스트 임베딩 인퍼런스."""

    config: CLAPMiniConfig = field(default_factory=CLAPMiniConfig)

    def __post_init__(self) -> None:
        if not _TRANSFORMERS_AVAILABLE:  # pragma: no cover - runtime guard
            raise ImportError(
                "transformers가 설치되어 있지 않습니다. "
                "pip install transformers 를 실행한 뒤 다시 시도하세요."
            )

        if isinstance(self.config.cache_dir, str):
            self.config.cache_dir = Path(self.config.cache_dir)
        if isinstance(self.config.embedding_cache_path, str):
            self.config.embedding_cache_path = Path(self.config.embedding_cache_path)

        self._device = torch.device(
            self.config.device
            if self.config.device is not None
            else ("cuda" if torch.cuda.is_available() else "cpu")
        )
        self._processor = AutoProcessor.from_pretrained(
            self.config.model_id, cache_dir=self._cache_dir
        )
        self._model = AutoModel.from_pretrained(
            self.config.model_id, cache_dir=self._cache_dir
        ).to(self._device)
        self._model.eval()
        self._dtype = getattr(torch, self.config.dtype, torch.float32)

        self._embedding_cache: Dict[str, List[float]] = {}
        if self.config.embedding_cache_path is not None:
            self._load_cache(self.config.embedding_cache_path)

    @property
    def _cache_dir(self) -> Optional[str]:
        return str(self.config.cache_dir) if self.config.cache_dir is not None else None

    def _load_cache(self, path: Path) -> None:
        if path.exists():
            try:
                self._embedding_cache = json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:  # pragma: no cover - defensive
                logging.warning("CLAP cache를 불러오지 못했습니다: %s", exc)

    def _save_cache(self) -> None:
        if self.config.embedding_cache_path is None:
            return
        self.config.embedding_cache_path.parent.mkdir(parents=True, exist_ok=True)
        with self.config.embedding_cache_path.open("w", encoding="utf-8") as fp:
            json.dump(self._embedding_cache, fp, ensure_ascii=False, indent=2)

    def encode_text(
        self,
        texts: Iterable[str],
        *,
        normalize: Optional[bool] = None,
        use_cache: bool = True,
    ) -> np.ndarray:
        """텍스트를 CLAP 임베딩으로 변환."""

        normalized = self.config.normalize if normalize is None else normalize
        texts_list = [t.strip() for t in texts]

        cached_vectors: Dict[int, np.ndarray] = {}
        to_compute: List[tuple[int, str]] = []
        for idx, text in enumerate(texts_list):
            if use_cache and text in self._embedding_cache:
                cached_vectors[idx] = np.asarray(
                    self._embedding_cache[text], dtype=np.float32
                )
            else:
                to_compute.append((idx, text))

        newly_computed: Dict[int, np.ndarray] = {}
        if to_compute:
            work_texts = [text for _, text in to_compute]
            inputs = self._processor(
                text=work_texts,
                return_tensors="pt",
                padding=True,
                truncation=True,
            )
            inputs = {k: v.to(self._device) for k, v in inputs.items()}
            with torch.no_grad():
                embeds = self._model.get_text_features(**inputs).to(self._dtype)
            if normalized:
                embeds = torch.nn.functional.normalize(embeds, dim=-1)

            for offset, (idx, text) in enumerate(to_compute):
                vector = embeds[offset].cpu().numpy()
                newly_computed[idx] = vector
                if use_cache:
                    self._embedding_cache[text] = vector.astype(np.float32).tolist()

            if use_cache and self.config.embedding_cache_path is not None:
                self._save_cache()

        sample_vector = next(iter(cached_vectors.values()), None)
        if sample_vector is None:
            sample_vector = next(iter(newly_computed.values()), None)
        if sample_vector is None:
            raise ValueError("인코딩할 텍스트가 비어 있습니다.")

        embed_dim = sample_vector.shape[-1]
        result = np.zeros((len(texts_list), embed_dim), dtype=np.float32)

        for idx in range(len(texts_list)):
            if idx in cached_vectors:
                result[idx] = cached_vectors[idx]
            elif idx in newly_computed:
                result[idx] = newly_computed[idx]

        return result

    def encode_text_to_file(
        self,
        text: str,
        output_path: Path,
        *,
        normalize: Optional[bool] = None,
        use_cache: bool = True,
    ) -> Path:
        embedding = self.encode_text([text], normalize=normalize, use_cache=use_cache)[0]
        output_path.parent.mkdir(parents=True, exist_ok=True)
        np.save(output_path, embedding.astype(np.float32))
        return output_path


__all__ = ["CLAPMiniConfig", "CLAPMiniEncoder"]
