import re
from difflib import SequenceMatcher

from app.schemas.review import CoverLetterSuggestion
from app.services.anonymization_service import AnonymizationService


class SuggestionService:
    MAX_SUGGESTIONS = 7
    SEVERITY_ORDER = {"high": 0, "medium": 1, "low": 2}
    SENTENCE_PATTERN = re.compile(r"[^.!?\n。！？]+(?:[.!?。！？]+|$)")

    def __init__(self) -> None:
        self.anonymizer = AnonymizationService()

    def process(self, suggestions: list[CoverLetterSuggestion], cover_letter_text: str) -> list[CoverLetterSuggestion]:
        processed: list[CoverLetterSuggestion] = []
        seen_targets: set[tuple[str, str]] = set()

        for suggestion in suggestions:
            original_text = (suggestion.original_text or "").strip()
            suggested_text = self._normalize_suggested_text((suggestion.suggested_text or "").strip(), original_text)
            suggested_text = self.anonymizer.anonymize_text(suggested_text)
            issue = (suggestion.issue or "").strip()
            reason = (suggestion.reason or "").strip()
            if not suggested_text:
                continue

            match = self._resolve_match(cover_letter_text, original_text, suggestion.start_index, suggestion.end_index)
            matched_original = match["text"] if match else original_text
            dedupe_key = (self._compact(matched_original), self._compact(suggested_text))
            if dedupe_key in seen_targets:
                continue

            confidence = self._clamp_confidence(suggestion.confidence)
            if match:
                start_index = match["start"]
                end_index = match["end"]
                if match["source"] != "exact":
                    confidence = min(confidence, 0.74)
            else:
                start_index = None
                end_index = None
                confidence = min(confidence, 0.45)

            if self.anonymizer.detect_remaining_pii(suggested_text):
                suggested_text = self.anonymizer.anonymize_text(suggested_text)

            if self._repeats_nearby_context(suggested_text, matched_original, cover_letter_text, start_index, end_index):
                suggested_text = self._non_repeating_rewrite(matched_original, suggestion.category)
                if self._repeats_nearby_context(suggested_text, matched_original, cover_letter_text, start_index, end_index):
                    continue

            processed.append(
                CoverLetterSuggestion(
                    id="",
                    severity=suggestion.severity,
                    category=suggestion.category,
                    original_text=matched_original,
                    start_index=start_index,
                    end_index=end_index,
                    issue=issue or "문장 보완 필요",
                    reason=reason or "직무 적합성과 설득력을 높이기 위해 문장을 더 구체화할 필요가 있습니다.",
                    suggested_text=suggested_text,
                    apply_type=suggestion.apply_type,
                    confidence=confidence,
                )
            )
            seen_targets.add(dedupe_key)

        processed.sort(
            key=lambda item: (
                item.start_index is None,
                self.SEVERITY_ORDER.get(item.severity, 9),
                -(item.confidence or 0),
                item.start_index if item.start_index is not None else 10**9,
            )
        )
        limited = processed[: self.MAX_SUGGESTIONS]
        return [item.model_copy(update={"id": f"sug-{index}"}) for index, item in enumerate(limited, start=1)]

    def _resolve_match(
        self,
        cover_letter_text: str,
        original_text: str,
        start_index: int | None,
        end_index: int | None,
    ) -> dict[str, int | str] | None:
        if not cover_letter_text or not original_text:
            return None

        if (
            start_index is not None
            and end_index is not None
            and 0 <= start_index < end_index <= len(cover_letter_text)
            and cover_letter_text[start_index:end_index] == original_text
        ):
            return {"start": start_index, "end": end_index, "text": original_text, "source": "exact"}

        exact_matches = self._find_all(cover_letter_text, original_text)
        if exact_matches:
            start, end = self._pick_nearest(exact_matches, start_index)
            return {"start": start, "end": end, "text": cover_letter_text[start:end], "source": "exact"}

        for candidate in self._extract_sentences(original_text):
            if len(self._compact(candidate)) < 8:
                continue
            matches = self._find_all(cover_letter_text, candidate)
            if matches:
                start, end = self._pick_nearest(matches, start_index)
                return {"start": start, "end": end, "text": cover_letter_text[start:end], "source": "sentence"}

        close_sentence = self._find_close_sentence(cover_letter_text, original_text, start_index)
        if close_sentence:
            start, end, text = close_sentence
            return {"start": start, "end": end, "text": text, "source": "fuzzy"}

        return None

    def _find_close_sentence(
        self, cover_letter_text: str, original_text: str, start_index: int | None
    ) -> tuple[int, int, str] | None:
        candidates = self._extract_sentences_with_positions(cover_letter_text)
        source_candidates = self._extract_sentences(original_text) or [original_text]
        best: tuple[float, int, int, str] | None = None

        for start, end, sentence in candidates:
            for source in source_candidates:
                score = self._similarity(sentence, source)
                if start_index is not None:
                    distance_penalty = min(abs(start - start_index) / max(len(cover_letter_text), 1), 0.2)
                    score -= distance_penalty
                if best is None or score > best[0]:
                    best = (score, start, end, sentence)

        if best and best[0] >= 0.5:
            return best[1], best[2], best[3]
        return None

    def _extract_sentences(self, text: str) -> list[str]:
        return [
            match.group(0).strip()
            for match in self.SENTENCE_PATTERN.finditer(text or "")
            if match.group(0).strip() and len(self._compact(match.group(0))) >= 4
        ]

    def _extract_sentences_with_positions(self, text: str) -> list[tuple[int, int, str]]:
        sentences: list[tuple[int, int, str]] = []
        for match in self.SENTENCE_PATTERN.finditer(text or ""):
            sentence = match.group(0).strip()
            if not sentence or len(self._compact(sentence)) < 4:
                continue
            offset = len(match.group(0)) - len(match.group(0).lstrip())
            start = match.start() + offset
            sentences.append((start, start + len(sentence), sentence))
        return sentences

    def _find_all(self, text: str, target: str) -> list[tuple[int, int]]:
        matches: list[tuple[int, int]] = []
        cursor = 0
        while target:
            index = text.find(target, cursor)
            if index == -1:
                break
            matches.append((index, index + len(target)))
            cursor = index + max(len(target), 1)
        return matches

    def _pick_nearest(self, matches: list[tuple[int, int]], start_index: int | None) -> tuple[int, int]:
        if start_index is None:
            return matches[0]
        return min(matches, key=lambda item: abs(item[0] - start_index))

    def _similarity(self, left: str, right: str) -> float:
        left_compact = self._compact(left)
        right_compact = self._compact(right)
        if not left_compact or not right_compact:
            return 0.0
        sequence_score = SequenceMatcher(None, left_compact, right_compact).ratio()
        left_tokens = set(re.findall(r"[\w가-힣]+", left_compact))
        right_tokens = set(re.findall(r"[\w가-힣]+", right_compact))
        token_score = len(left_tokens & right_tokens) / max(len(left_tokens | right_tokens), 1)
        if token_score == 0 and sequence_score < 0.62:
            return 0.0
        return max(sequence_score, token_score)

    def _compact(self, text: str) -> str:
        return re.sub(r"\s+", "", (text or "").strip()).lower()

    def _clamp_confidence(self, value: float) -> float:
        return round(max(0.0, min(1.0, float(value))), 2)

    def _normalize_suggested_text(self, suggested_text: str, original_text: str) -> str:
        text = suggested_text.strip()
        if not text:
            return ""

        quoted_match = None
        for pattern in (r"'([^']{6,})'", r'"([^"]{6,})"', r"“([^”]{6,})”", r"‘([^’]{6,})’"):
            quoted_match = re.search(pattern, text)
            if quoted_match:
                break

        if quoted_match:
            candidate = quoted_match.group(1).strip()
            if candidate and candidate != original_text:
                return candidate

        cleanup_markers = [
            "처럼",
            "추가해 주세요",
            "추가해주세요",
            "적어 주세요",
            "적어주세요",
            "바꿔 주세요",
            "바꿔주세요",
            "써 주세요",
            "써주세요",
            "넣어 주세요",
            "넣어주세요",
        ]
        for marker in cleanup_markers:
            index = text.find(marker)
            if index > 0:
                text = text[:index].strip(" .,:;\n")
                break

        if text.startswith(original_text) and len(text) > len(original_text) + 8:
            text = text[len(original_text) :].strip(" .,:;\n")

        return text.strip()

    def _repeats_nearby_context(
        self,
        suggested_text: str,
        original_text: str,
        cover_letter_text: str,
        start_index: int | None,
        end_index: int | None,
    ) -> bool:
        if start_index is None or end_index is None:
            return False

        nearby = self._nearby_sentences(cover_letter_text, start_index, end_index, radius=3)
        original_compact = self._compact(original_text)
        suggested_keywords = set(self._extract_fact_keywords(suggested_text))
        original_keywords = set(self._extract_fact_keywords(original_text))
        newly_added_keywords = suggested_keywords - original_keywords

        for sentence in nearby:
            if self._compact(sentence) == original_compact:
                continue
            if self._similarity(sentence, suggested_text) >= 0.58:
                return True
            nearby_keywords = set(self._extract_fact_keywords(sentence))
            if len(newly_added_keywords & nearby_keywords) >= 2:
                return True
        return False

    def _nearby_sentences(self, text: str, start: int, end: int, *, radius: int) -> list[str]:
        sentences = self._extract_sentences_with_positions(text)
        current_index = next(
            (index for index, (sent_start, sent_end, _sentence) in enumerate(sentences) if sent_start == start and sent_end == end),
            None,
        )
        if current_index is None:
            current_index = next(
                (index for index, (sent_start, sent_end, _sentence) in enumerate(sentences) if sent_start <= start < sent_end or sent_start < end <= sent_end),
                None,
            )
        if current_index is None:
            return []
        window = sentences[max(0, current_index - radius) : current_index + radius + 1]
        return [sentence for _sent_start, _sent_end, sentence in window]

    def _extract_fact_keywords(self, text: str) -> list[str]:
        candidates = [
            "Java",
            "Python",
            "Git",
            "PHP",
            "MVC",
            "OCR",
            "Spring",
            "JSP",
            "MySQL",
            "ASP",
            "Open API",
            "네이버 뉴스 API",
            "OpenAI Codex",
            "사내 홈페이지",
            "계약서 자동 검토 웹서비스",
            "전자계약",
            "정보 추출",
            "관리자 기능",
            "LMS",
            "운영",
            "유지보수",
            "기능 개선",
            "수강신청",
            "온라인 강의",
            "출석",
            "시험",
            "문제 분석",
            "기능 구현",
            "구조 이해",
            "서비스 개선",
        ]
        lowered = text.lower()
        found: list[str] = []
        for candidate in candidates:
            if candidate.lower() in lowered and candidate not in found:
                found.append(candidate)
        return found

    def _non_repeating_rewrite(self, original_text: str, category: str) -> str:
        if category == "achievement":
            return (
                "저는 문제가 해결될 때까지 원인을 하나씩 확인하고, 확인한 내용을 기록해 다음 작업에서 같은 실수를 줄이려 했습니다."
            )
        if category == "specificity":
            return (
                "낯선 문제가 생겼을 때도 바로 넘기지 않고 원인을 하나씩 확인하며, 확인한 내용을 다음 작업에 반영하려고 했습니다."
            )
        if category == "job_fit":
            return "이 경험을 바탕으로 업무에서도 문제를 성급하게 판단하지 않고, 필요한 내용을 확인하며 차근차근 처리하겠습니다."
        return "저는 문제를 마주했을 때 바로 결론을 내리기보다, 원인을 확인하고 기록하며 해결 방향을 좁혀 가는 편입니다."
