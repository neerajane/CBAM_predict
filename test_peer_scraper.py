import json
import unittest
from unittest.mock import Mock, patch

from peer_scraper import PeerSearchError, fallback_peer_rows, search_top_indian_peers


def make_peer(company: str, value: float) -> dict:
    return {
        "company": company,
        "intensity_tco2e_per_tonne": value,
        "reporting_year": 2025,
        "product": "crude steel",
        "scope": "Scope 1 + Scope 2",
        "source_url": f"https://example.com/{company.replace(' ', '-').lower()}",
    }


class PeerScraperTests(unittest.TestCase):
    def test_fallbacks_are_five_explicitly_illustrative_rows(self) -> None:
        rows = fallback_peer_rows("Steel")

        self.assertEqual(len(rows), 5)
        self.assertEqual(
            [row["company"] for row in rows],
            [
                "Tata Steel",
                "JSW Steel",
                "AM/NS India",
                "Steel Authority of India (SAIL)",
                "Jindal Steel",
            ],
        )
        self.assertTrue(all(row["type"] == "Demo estimate" for row in rows))
        self.assertTrue(all("not company-reported" in row["product"] for row in rows))

    @patch("peer_scraper.requests.post")
    def test_returns_five_lowest_comparable_peers_and_citations(self, post: Mock) -> None:
        peers = [make_peer(f"Steel Co {number}", float(number)) for number in range(6, 0, -1)]
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "text",
                            "text": f"```json\n{json.dumps({'peers': peers})}\n```",
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "title": "Company report",
                                    "url": peer["source_url"],
                                }
                                for peer in peers
                            ],
                        }
                    ],
                }
            ]
        }
        post.return_value = response

        result, citations = search_top_indian_peers("secret-key", "Steel")

        self.assertEqual([peer.intensity_tco2e_per_tonne for peer in result], [1, 2, 3, 4, 5])
        self.assertEqual(len(result), 5)
        self.assertTrue(
            {peer.source_url for peer in result}
            <= {citation["url"] for citation in citations}
        )
        request_body = post.call_args.kwargs["json"]
        self.assertIn("Steel", request_body["input"])
        self.assertNotIn("carbon_intensity", request_body["input"])
        self.assertEqual(post.call_args.kwargs["headers"]["x-goog-api-key"], "secret-key")

    @patch("peer_scraper.requests.post")
    def test_rejects_result_without_grounding_citations(self, post: Mock) -> None:
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {"type": "text", "text": json.dumps({"peers": [make_peer("Steel Co", 1)]})}
                    ],
                }
            ]
        }
        post.return_value = response

        with self.assertRaisesRegex(PeerSearchError, "no Google Search citations"):
            search_top_indian_peers("secret-key", "Steel")

    @patch("peer_scraper.requests.post")
    def test_rejects_peer_source_not_present_in_search_citations(self, post: Mock) -> None:
        peer = make_peer("Steel Co", 1)
        response = Mock()
        response.ok = True
        response.json.return_value = {
            "steps": [
                {
                    "type": "model_output",
                    "content": [
                        {
                            "type": "text",
                            "text": json.dumps({"peers": [peer]}),
                            "annotations": [
                                {
                                    "type": "url_citation",
                                    "title": "Unrelated source",
                                    "url": "https://example.com/not-the-peer-source",
                                }
                            ],
                        }
                    ],
                }
            ]
        }
        post.return_value = response

        with self.assertRaisesRegex(PeerSearchError, "No comparable, cited"):
            search_top_indian_peers("secret-key", "Steel")

    @patch("peer_scraper.requests.post")
    def test_surfaces_gemini_http_errors(self, post: Mock) -> None:
        response = Mock()
        response.ok = False
        response.status_code = 401
        response.text = "invalid API key"
        post.return_value = response

        with self.assertRaisesRegex(PeerSearchError, "HTTP 401"):
            search_top_indian_peers("bad-key", "Steel")


if __name__ == "__main__":
    unittest.main()
