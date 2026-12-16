# -*- coding: utf-8 -*-
"""跨模块版本：权重/词表/特征/乐器/技法。"""
from __future__ import annotations

WEIGHT_FORMAT = "scorelang.weights.v1"
MODEL_MANIFEST_VERSION = "scorelang.model.v2"

TOKENIZER_VERSION = "ms-token-3"
SUPPORTED_VOCAB_VERSIONS = ("ms-token-1", "ms-token-2", "ms-token-3")
FEATURE_VERSION = "s02-foundation-1"
S02_AUX_VERSION = "s02-aux-1"
S02_ADAPTER_VERSION = "s02-adapter-1"
INSTRUMENT_SCHEMA_VERSION = "inst-v1"
TECHNIQUE_SCHEMA_VERSION = "tech-v1"


def version_block() -> dict:
    return {
        "tokenizer_version": TOKENIZER_VERSION,
        "feature_version": FEATURE_VERSION,
        "s02_aux_version": S02_AUX_VERSION,
        "s02_adapter_version": S02_ADAPTER_VERSION,
        "instrument_schema_version": INSTRUMENT_SCHEMA_VERSION,
        "technique_schema_version": TECHNIQUE_SCHEMA_VERSION,
    }
