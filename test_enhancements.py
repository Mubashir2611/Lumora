import sys
import tempfile
import unittest
from types import ModuleType
from pathlib import Path
from unittest.mock import patch

from ingestion.document_parser import _PageTextParser, _text_pages, _validate_public_url, parse_document
from memory.session_memory import SessionMemory
from qa.citations import (
    build_sources,
    cited_source_numbers,
    citation_warning_message,
    invalid_source_numbers,
)
from qa.research_workflows import research_system_prompt
from retrieval.hybrid import query_terms, reciprocal_rank_fusion


class EnhancementTests(unittest.TestCase):
    def test_txt_import_preserves_text_and_source_metadata(self):
        parser_stub = ModuleType("ingestion.pdf_parser")
        parser_stub.extract_metadata_with_llm = lambda text: {
            "title": "Extracted title",
            "authors": "Ada Lovelace"
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            text_file = Path(temp_dir) / "notes.txt"
            text_file.write_text("A research note\nwith multiple lines.", encoding="utf-8")
            with patch.dict(sys.modules, {"ingestion.pdf_parser": parser_stub}):
                result = parse_document(str(text_file))

        self.assertEqual(result["metadata"]["title"], "Extracted title")
        self.assertEqual(result["metadata"]["authors"], ["Ada Lovelace"])
        self.assertEqual(result["pages"][0]["page"], "N/A")
        self.assertIn("A research note", result["pages"][0]["text"])
        self.assertEqual(result["total_pages"], 1)

    def test_text_pages_reject_empty_input(self):
        with self.assertRaisesRegex(ValueError, "No readable text"):
            _text_pages(" \n ")

    def test_public_url_validation_rejects_non_global_addresses(self):
        private_result = [(None, None, None, None, ("127.0.0.1", 80))]
        with patch("ingestion.document_parser.socket.getaddrinfo", return_value=private_result):
            with self.assertRaisesRegex(ValueError, "publicly reachable"):
                _validate_public_url("http://localhost/private")

    def test_html_parser_extracts_title_and_ignores_scripts(self):
        parser = _PageTextParser()
        parser.feed("<title>Paper title</title><p>Useful paper text</p><script>secret()</script>")

        self.assertEqual(" ".join(parser.title_parts).strip(), "Paper title")
        self.assertIn("Useful paper text", "".join(parser.parts))
        self.assertNotIn("secret", "".join(parser.parts))

    def test_hybrid_search_helpers_combine_rankings_and_remove_stop_words(self):
        self.assertEqual(
            query_terms("What are the results of self-attention?"),
            ["results", "self-attention"]
        )
        fused = reciprocal_rank_fusion(
            [[{"id": "a", "text": "semantic"}, {"id": "b", "text": "other"}],
             [{"id": "b", "text": "lexical"}, {"id": "c", "text": "term"}]],
            limit=3
        )

        self.assertEqual([item["id"] for item in fused], ["b", "a", "c"])
        self.assertGreater(fused[0]["score"], fused[1]["score"])

    def test_citations_map_each_source_and_discard_unknown_numbers(self):
        sources = build_sources([
            {"title": "Paper A", "section": "Results", "page": 4, "text": "Exact evidence."}
        ])

        self.assertEqual(sources[0]["citation"], "[1]")
        self.assertEqual(sources[0]["excerpt"], "Exact evidence.")
        self.assertEqual(
            cited_source_numbers("Claim [1], unsupported [3], repeated [1].", 1),
            [1]
        )
        self.assertEqual(
            invalid_source_numbers("Claim [1], unsupported [3], bad [0].", 1),
            [0, 3]
        )

    def test_compare_citation_warning_catches_missing_and_unknown_markers(self):
        self.assertIn(
            "No valid citation markers",
            citation_warning_message("An uncited claim.", 2)
        )
        self.assertIn(
            "[3]",
            citation_warning_message("Claim [1] with unknown [3].", 2)
        )
        self.assertIsNone(citation_warning_message("Supported claim [1].", 2))
        self.assertIsNone(citation_warning_message("No sources.", 0))

    def test_literature_review_prompt_requires_cited_synthesis(self):
        prompt = research_system_prompt("literature_review").lower()

        self.assertIn("shared themes", prompt)
        self.assertIn("disagreements", prompt)
        self.assertIn("research gaps", prompt)
        self.assertIn("exact excerpt markers", prompt)
        self.assertIn("retrieved excerpts", prompt)
        self.assertNotEqual(prompt, research_system_prompt("comparison").lower())
        with self.assertRaisesRegex(ValueError, "Choose comparison"):
            research_system_prompt("unknown")

    def test_session_memory_isolated_between_conversations(self):
        memory = SessionMemory()
        memory.add_message("user", "private context", session_id="first")
        memory.add_message("user", "other context", session_id="second")

        self.assertIn("private context", memory.get_context_string("first"))
        self.assertNotIn("other context", memory.get_context_string("first"))
        memory.clear("first")
        self.assertEqual(memory.get_context_string("first"), "")
        self.assertIn("other context", memory.get_context_string("second"))


if __name__ == "__main__":
    unittest.main()
