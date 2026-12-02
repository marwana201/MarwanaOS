"""Unified Mathematical Content Model — Fase 1.

Gecentreerde representatie van wiskundige content (MathDocument,
MathBlock, ContentNode, AnswerNode, StepNode) met serialisatie,
validatie en idempotente v1→v2-migratie.
"""
from .model import (SCHEMA_VERSION, BLOCK_TYPES, SEGMENT_TYPES, ROLES,
                    LEVELS, DOCUMENT_KINDS, CONTENT_FORMATS,
                    DEFAULT_ROLE, Segment, ContentNode, StepNode,
                    AnswerNode, MathBlock, MathDocument,
                    block_type, block_prompt_text, block_answer_text,
                    block_explanation_text, block_points)
from .serialize import (content_from_dict, make_answer_node,
                        answer_from_dict, answer_to_dict,
                        block_from_dict, block_to_dict,
                        is_v2_block, migrate_block,
                        document_from_dict, document_to_dict,
                        is_v2_document, migrate_document)
from .display import (latex_to_text, content_display_text,
                      block_field_display)
from .validate import Issue, validate_block, validate_document, \
    has_errors

__all__ = [
    "SCHEMA_VERSION", "BLOCK_TYPES", "SEGMENT_TYPES", "ROLES", "LEVELS",
    "DOCUMENT_KINDS", "CONTENT_FORMATS", "DEFAULT_ROLE",
    "Segment", "ContentNode", "StepNode", "AnswerNode",
    "MathBlock", "MathDocument",
    "block_type", "block_prompt_text", "block_answer_text",
    "block_explanation_text", "block_points",
    "content_from_dict", "make_answer_node", "answer_from_dict",
    "answer_to_dict", "block_from_dict", "block_to_dict",
    "is_v2_block", "migrate_block", "document_from_dict",
    "document_to_dict", "is_v2_document", "migrate_document",
    "Issue", "validate_block", "validate_document", "has_errors",
    "latex_to_text", "content_display_text", "block_field_display",
]
