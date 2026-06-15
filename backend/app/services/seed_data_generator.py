import json
from collections import Counter
from pathlib import Path

from app.schemas.review import AIReviewResponse
from app.services.anonymization_service import AnonymizationService


class SeedDataGenerator:
    ROLE_CONFIGS = {
        "웹개발자 신입": {
            "posting_keywords": ["문제 해결", "협업", "API", "테스트", "배포"],
            "posting_summary": "SaaS 서비스의 백엔드 기능 개발, API 연동, 테스트, 배포 과정을 함께 맡을 신입 개발자를 찾는 공고",
            "experience_pool": [
                "팀 프로젝트에서 일정 관리 화면과 알림 API를 구현하며 응답 구조를 정리했다",
                "게시판 서비스에서 오류 로그를 확인하고 예외 처리 기준을 문서화했다",
                "사용자 피드백을 바탕으로 검색 필터와 화면 동선을 다시 설계했다",
                "프론트엔드와 백엔드 연결 과정에서 에러 재현 조건을 정리하고 공유했다",
            ],
        },
        "사무직": {
            "posting_keywords": ["문서 작성", "정확성", "일정 관리", "협업", "업무 효율"],
            "posting_summary": "운영지원 조직에서 문서 정리, 일정 조율, 반복 업무 개선을 맡을 사무직 채용 공고",
            "experience_pool": [
                "운영 지원 업무에서 신청 서류 누락 항목을 점검하는 체크리스트를 만들었다",
                "회의 준비 자료를 부서별로 정리해 일정 변경 전달 속도를 높였다",
                "반복 보고 양식을 표준화해 담당자별 작성 편차를 줄였다",
                "업무 요청 접수 기록을 정리해 누락 가능성을 낮췄다",
            ],
        },
        "교육행정": {
            "posting_keywords": ["행정 처리", "민원 응대", "정확성", "문서 관리", "조율"],
            "posting_summary": "교육 운영팀에서 학사 안내, 민원 응대, 일정 조율, 공지 작성을 맡을 교육행정 채용 공고",
            "experience_pool": [
                "교육 프로그램에서 안내 문안을 정리해 반복 문의를 줄였다",
                "수강 일정 변경 내용을 문서화해 담당자가 같은 기준으로 응대하게 했다",
                "문의 유형별 응대 기준을 정리해 답변 속도를 높였다",
                "운영 자료 배포 순서를 체크리스트로 만들어 누락을 방지했다",
            ],
        },
        "마케팅": {
            "posting_keywords": ["성과 지표", "콘텐츠", "캠페인", "고객", "분석"],
            "posting_summary": "브랜드 마케팅팀에서 콘텐츠 실험, 반응 분석, 캠페인 운영을 함께 맡을 주니어 마케터 채용 공고",
            "experience_pool": [
                "브랜드 과제에서 문구 버전별 반응 차이를 비교했다",
                "콘텐츠 업로드 일정과 채널별 메시지를 분리해 운영 효율을 높였다",
                "캠페인 회고 문서를 만들어 다음 실행 때 수정 포인트를 정리했다",
                "고객 반응을 비교하며 메시지 우선순위를 조정했다",
            ],
        },
        "사회복지사": {
            "posting_keywords": ["사례관리", "대상자 지원", "기록", "프로그램 운영", "위기 대응"],
            "posting_summary": "복지기관에서 사례관리, 프로그램 운영 기록, 대상자 지원 연계를 맡을 사회복지사 채용 공고",
            "experience_pool": [
                "지원 프로그램에서 참여자 활동 기록 양식을 정리했다",
                "상담 내용을 기준별로 정리해 후속 지원 방향을 공유했다",
                "운영 일정과 참여자 문의를 함께 관리하며 누락 없는 대응 흐름을 만들었다",
                "협력기관 전달 내용을 문서화해 지원 연계 과정을 정리했다",
            ],
        },
    }

    SCENARIOS = [
        "too_abstract",
        "too_short",
        "too_long",
        "no_numbers",
        "weak_job_relevance",
        "poor_structure",
        "strong_needs_polishing",
        "career_changer",
        "no_experience",
        "project_experience",
    ]

    SCENARIO_NOTES = {
        "too_abstract": "강점은 보이지만 표현이 추상적으로 머무르는 편",
        "too_short": "핵심 경험이 짧게 지나가 읽는 사람이 근거를 확인하기 어려운 편",
        "too_long": "좋은 소재가 많지만 문단의 초점이 흐려지는 편",
        "no_numbers": "행동은 보이지만 변화의 크기나 범위가 덜 드러나는 편",
        "weak_job_relevance": "경험과 지원 직무의 연결이 약하게 보이는 편",
        "poor_structure": "문단 순서가 정리되면 설득력이 더 살아나는 편",
        "strong_needs_polishing": "경험의 방향은 좋고 문장 밀도만 조금 더 다듬으면 되는 편",
        "career_changer": "전환 동기와 이전 경험의 연결 근거가 더 필요한 편",
        "no_experience": "실무 경험 부족을 학습 태도와 프로젝트 근거로 보완해야 하는 편",
        "project_experience": "프로젝트 경험을 성과와 역할 중심으로 더 선명하게 만들 수 있는 편",
    }

    def __init__(self) -> None:
        self.anonymizer = AnonymizationService()

    def generate_dataset(self, count_per_role: int) -> list[dict]:
        samples: list[dict] = []
        for role, config in self.ROLE_CONFIGS.items():
            for index in range(count_per_role):
                scenario = self.SCENARIOS[index % len(self.SCENARIOS)]
                samples.append(
                    self._build_sample(
                        job_role=role,
                        role_config=config,
                        scenario=scenario,
                        sequence=index + 1,
                    )
                )
        return samples

    def export(self, samples: list[dict], output_path: Path) -> None:
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text("\n".join(json.dumps(sample, ensure_ascii=False) for sample in samples), encoding="utf-8")

    def validate_samples(self, samples: list[dict]) -> dict:
        seen_cover_letters = set()
        duplicate_count = 0
        pii_issues = 0
        schema_errors = 0
        assistant_json_errors = 0
        score_errors = 0

        for sample in samples:
            cover_letter = sample["original_cover_letter"]
            if cover_letter in seen_cover_letters:
                duplicate_count += 1
            seen_cover_letters.add(cover_letter)

            text_bundle = "\n".join(
                [
                    sample["fictional_job_posting_summary"],
                    sample["resume_summary"],
                    sample["original_cover_letter"],
                    sample["training_record"]["messages"][1]["content"],
                    sample["training_record"]["messages"][2]["content"],
                ]
            )
            if self.anonymizer.detect_remaining_pii(text_bundle):
                pii_issues += 1

            try:
                AIReviewResponse.model_validate(sample["review_result"])
            except Exception:  # noqa: BLE001
                schema_errors += 1

            try:
                assistant_payload = json.loads(sample["training_record"]["messages"][2]["content"])
                AIReviewResponse.model_validate(assistant_payload)
            except Exception:  # noqa: BLE001
                assistant_json_errors += 1

            if not self._scores_valid(sample["review_result"]):
                score_errors += 1

        return {
            "total_samples": len(samples),
            "duplicate_count": duplicate_count,
            "pii_issues": pii_issues,
            "schema_errors": schema_errors,
            "assistant_json_errors": assistant_json_errors,
            "score_errors": score_errors,
            "job_role_counts": Counter(sample["job_role"] for sample in samples),
        }

    def _build_sample(self, *, job_role: str, role_config: dict, scenario: str, sequence: int) -> dict:
        experience = role_config["experience_pool"][sequence % len(role_config["experience_pool"])]
        posting_summary = role_config["posting_summary"]
        resume_summary = self._build_resume_summary(job_role, experience, scenario, sequence)
        original_cover_letter = self._build_cover_letter(job_role, experience, scenario, sequence)
        review_result = self._build_review_result(job_role, original_cover_letter, role_config["posting_keywords"], scenario)
        training_record = {
            "messages": [
                {
                    "role": "system",
                    "content": "You are an expert Korean resume and cover letter coach. You provide strict, practical, job-relevant feedback.",
                },
                {
                    "role": "user",
                    "content": (
                        f"지원 직무: {job_role}\n"
                        f"채용공고: {posting_summary}\n"
                        f"이력서 요약: {resume_summary}\n"
                        f"자기소개서 원문: {original_cover_letter}"
                    ),
                },
                {"role": "assistant", "content": json.dumps(review_result, ensure_ascii=False)},
            ],
            "metadata": {
                "job_role": job_role,
                "source_type": "manual_seed",
                "data_source": "manual_seed",
                "score": review_result["total_score"],
                "quality_status": "draft",
                "reviewed_by_human": False,
                "contains_real_user_data": False,
            },
        }
        return {
            "job_role": job_role,
            "fictional_job_posting_summary": posting_summary,
            "resume_summary": resume_summary,
            "original_cover_letter": original_cover_letter,
            "review_result": review_result,
            "data_source": "manual_seed",
            "quality_status": "draft",
            "training_record": training_record,
        }

    def _build_resume_summary(self, job_role: str, experience: str, scenario: str, sequence: int) -> str:
        scenario_hint = {
            "career_changer": "다른 직무에서 정리와 협업을 경험한 뒤 전환을 준비 중",
            "no_experience": "실무 경험은 적지만 과제와 활동을 통해 직무 기초를 정리 중",
            "project_experience": "프로젝트 경험을 중심으로 직무 관련 역량을 정리 중",
        }.get(scenario, "과제와 대외 활동 경험을 직무에 맞게 정리 중")
        scope = 2 + (sequence % 6)
        return f"{job_role} 지원자 요약. {experience}. 관련 활동 {scope}가지를 중심으로 {scenario_hint}."

    def _build_cover_letter(self, job_role: str, experience: str, scenario: str, sequence: int) -> str:
        metric_sentence = self._build_metric_sentence(job_role, sequence)
        templates = {
            "too_abstract": (
                f"저는 {job_role} 직무에서 필요한 책임감과 성실함을 갖추고 있다고 생각합니다. "
                f"{experience}. 이런 경험이 있었지만, 아직 그 경험을 구체적인 성과로 설명하는 데는 부족함이 있습니다. "
                "맡은 일은 끝까지 해내려는 편이고, 새로운 환경에서도 빠르게 배우려고 노력했습니다."
            ),
            "too_short": f"{job_role} 직무에서 성장하고 싶습니다. {experience}. 맡은 일을 꾸준히 배우겠습니다.",
            "too_long": (
                f"저는 {job_role}에 지원하기 위해 여러 활동을 돌아보았습니다. {experience}. "
                "처음에는 작은 업무라고 생각했지만 실제로는 여러 사람의 기준을 맞추고, 일정에 맞게 결과물을 정리해야 하는 일이었습니다. "
                "그 과정에서 제가 맡은 역할을 더 잘 설명하고 싶었지만, 여러 경험을 한 번에 담으려다 보니 글의 초점이 흐려졌습니다. "
                "앞으로는 제가 한 일과 그 결과를 더 분명하게 정리해 직무와 연결하겠습니다."
            ),
            "no_numbers": (
                f"{experience}. 이 경험을 통해 업무 흐름을 확인하고 끝까지 처리하는 태도를 배웠습니다. "
                "다만 성과를 수치로 정리하지 못해 읽는 사람이 변화의 크기를 바로 이해하기 어려울 수 있습니다."
            ),
            "weak_job_relevance": (
                "저는 여러 활동을 하며 사람들과 소통하는 법을 배웠습니다. 동아리 행사 준비와 자료 정리를 맡으며 성실하게 참여했습니다. "
                f"{experience}. 아직 {job_role} 직무와 직접 연결되는 문장은 부족하지만, 새로운 업무에도 빠르게 적응할 수 있습니다."
            ),
            "poor_structure": (
                f"저는 맡은 일을 끝까지 하는 사람입니다. {experience}. 협업도 중요하고 배움도 중요하다고 생각합니다. "
                "그래서 직무에 필요한 역량을 키우고 싶습니다. 입사 후에는 성실하게 일하겠습니다."
            ),
            "strong_needs_polishing": (
                f"{experience}. 저는 문제가 생겼을 때 바로 넘기지 않고 원인을 기록한 뒤 다시 확인하는 방식으로 작업했습니다. "
                "이 과정에서 팀원과 기준을 맞추는 일이 결과물의 완성도를 높인다는 것을 배웠습니다. "
                "문장을 조금 더 다듬으면 경험의 강점이 더 분명하게 드러날 수 있습니다."
            ),
            "career_changer": (
                f"이전 활동에서 쌓은 정리 습관과 협업 경험을 바탕으로 {job_role} 직무로 전환하고자 합니다. {experience}. "
                "처음에는 용어와 업무 흐름이 낯설었지만, 필요한 기준을 정리하고 부족한 부분을 학습하며 적응했습니다."
            ),
            "no_experience": (
                f"직접적인 실무 경험은 많지 않지만 {job_role}에 필요한 기본 역량을 갖추기 위해 과제와 활동을 꾸준히 정리했습니다. "
                f"{experience}. 아직 현업 경험은 부족하지만 배운 내용을 빠르게 적용하고 피드백을 반영하는 태도를 강점으로 삼고 있습니다."
            ),
            "project_experience": (
                f"{experience}. 프로젝트를 진행하며 요구사항을 확인하고 제가 맡은 역할을 기준에 맞게 수행했습니다. "
                "작업 중 생긴 문제는 기록으로 남기고, 다음 단계에서 같은 실수가 반복되지 않도록 정리했습니다."
            ),
        }
        return f"{templates[scenario]} {metric_sentence}"

    def _build_metric_sentence(self, job_role: str, sequence: int) -> str:
        scope = 3 + (sequence % 7)
        duration = 2 + (sequence % 9)
        teammates = 2 + (sequence % 5)
        memo_count = 4 + (sequence % 11)
        revision_rounds = 1 + (sequence % 13)
        role_metrics = {
            "웹개발자 신입": (
                f"그 뒤로 오류 재현 조건 {scope}가지와 확인 메모 {memo_count}개를 따로 적고, {duration}주 동안 "
                f"수정 내역을 {revision_rounds}차례 정리해 비슷한 문제가 다시 생겼을 때 확인 순서를 빠르게 잡을 수 있었습니다."
            ),
            "사무직": (
                f"업무 요청 {scope * 2}건과 누락 확인 메모 {memo_count}개를 표로 남겼고, {duration}주 동안 "
                f"{revision_rounds}차례 양식을 고치며 반복 확인에 쓰는 시간을 줄일 수 있었습니다."
            ),
            "교육행정": (
                f"문의 유형 {scope}가지와 안내 메모 {memo_count}개를 나누어 기록했고, {teammates}명의 담당자가 "
                f"같은 기준으로 안내할 수 있도록 답변 흐름을 {revision_rounds}차례 정리했습니다."
            ),
            "마케팅": (
                f"콘텐츠 반응을 {scope}개 지표와 회고 메모 {memo_count}개로 비교했고, {duration}주간의 결과를 바탕으로 "
                f"문구 우선순위를 {revision_rounds}차례 다시 잡았습니다."
            ),
            "사회복지사": (
                f"참여자 기록을 {scope}개 항목과 후속 메모 {memo_count}개로 나누어 정리했고, {teammates}명과 공유해 "
                f"지원 흐름을 {revision_rounds}차례 확인했습니다."
            ),
        }
        return role_metrics.get(
            job_role,
            f"진행 중 확인한 내용을 {scope}개 항목과 메모 {memo_count}개로 정리하고, {duration}주 동안 보완점을 기록했습니다.",
        )

    def _build_review_result(self, job_role: str, original_cover_letter: str, keywords: list[str], scenario: str) -> dict:
        score_map = {
            "too_abstract": (64, 58, 52, 72, 60, 65, 55),
            "too_short": (55, 42, 35, 61, 50, 48, 40),
            "too_long": (71, 68, 58, 64, 70, 60, 66),
            "no_numbers": (72, 69, 49, 74, 71, 73, 67),
            "weak_job_relevance": (57, 63, 54, 72, 60, 68, 45),
            "poor_structure": (68, 66, 58, 63, 69, 52, 64),
            "strong_needs_polishing": (82, 78, 71, 79, 80, 77, 75),
            "career_changer": (63, 70, 56, 76, 69, 72, 58),
            "no_experience": (59, 62, 44, 74, 61, 69, 57),
            "project_experience": (79, 76, 68, 78, 77, 76, 73),
        }[scenario]
        scores = {
            "job_fit": score_map[0],
            "specificity": score_map[1],
            "achievement": score_map[2],
            "writing_quality": score_map[3],
            "uniqueness": score_map[4],
            "structure": score_map[5],
            "keyword_match": score_map[6],
        }
        total_score = round(sum(scores.values()) / len(scores), 1)
        missing_keywords = [keyword for keyword in keywords if keyword not in original_cover_letter][:3]
        first_sentence = original_cover_letter.split(".")[0].strip() + "."
        weakness_note = self.SCENARIO_NOTES[scenario]
        improved_cover_letter = self._rewrite_cover_letter(job_role, keywords, scenario)
        suggested_sentence = self._build_suggested_sentence(job_role, keywords, scenario)
        payload = {
            "total_score": total_score,
            "scores": scores,
            "summary": f"{job_role} 지원서로서 경험 소재는 확인됩니다. 다만 {weakness_note}이라, 역할과 결과를 한 문단 안에서 더 분명히 보여 주는 편이 좋습니다.",
            "problems": [
                "직무와 연결되는 경험 설명이 더 구체적으로 필요합니다.",
                "행동 이후 어떤 변화가 있었는지 보여 주는 근거가 부족합니다.",
                "문장의 초점과 구조를 정리하면 읽는 흐름이 더 좋아집니다.",
            ],
            "improvement_strategy": [
                "경험마다 상황, 역할, 행동, 결과 순서로 다시 정리합니다.",
                "가능한 부분에는 수치나 변화 전후를 한 가지 이상 붙입니다.",
                "채용공고의 핵심 키워드를 행동과 결과 문장에 자연스럽게 연결합니다.",
            ],
            "improved_cover_letter": improved_cover_letter,
            "interview_questions": [
                "이 경험에서 본인이 맡은 역할을 가장 구체적으로 설명해 주세요.",
                "성과를 수치나 변화 전후로 설명한다면 어떤 근거를 제시할 수 있나요?",
                "채용공고의 핵심 역량과 연결되는 경험 하나를 골라 설명해 주세요.",
            ],
            "missing_keywords": missing_keywords,
            "strengths": [
                "지원 동기와 성장 의지가 문안 안에서 확인됩니다.",
                "직무와 연결할 수 있는 경험 소재가 있습니다.",
                "과장된 표현보다 안정적인 태도를 중심으로 작성되어 있습니다.",
            ],
            "job_keywords": keywords,
            "rewritten_structure": [
                "지원 직무에서 필요한 역량을 먼저 한 문장으로 제시합니다.",
                "해당 역량을 보여 주는 경험을 상황, 행동, 결과 순서로 정리합니다.",
                "마지막 문장은 입사 후 업무 방식과 연결해 마무리합니다.",
            ],
            "evidence_suggestions": [
                "직접 맡은 역할, 함께 일한 인원, 처리한 건수 중 하나를 넣어 주세요.",
                "문제 해결 전후에 무엇이 달라졌는지 한 문장으로 적어 주세요.",
                "협업이 있었다면 본인이 조율하거나 기록한 기준을 구체화해 주세요.",
            ],
            "ats_keyword_notes": [
                f"{self._with_topic_particle(keywords[0])} 단순 키워드로 나열하기보다 실제 행동 문장에 넣는 편이 자연스럽습니다.",
                f"{keywords[1]} 경험은 결과 문장과 함께 쓰면 직무 적합도가 더 잘 보입니다.",
            ],
            "final_review_checklist": [
                "같은 의미의 문장이 반복되지 않는지 확인합니다.",
                "수정 방향 설명이 아니라 실제 자기소개서 문장으로 들어갔는지 확인합니다.",
                "문단 첫 문장과 마지막 문장이 지원 직무와 이어지는지 확인합니다.",
            ],
            "suggestions": [
                {
                    "id": "rewrite-1",
                    "severity": "medium",
                    "category": "specificity",
                    "original_text": first_sentence,
                    "issue": "첫 문장이 강점보다 포부 중심으로 시작해 경험의 설득력이 늦게 드러납니다.",
                    "reason": "지원 직무와 연결되는 행동을 먼저 보여 주면 이후 문단의 흐름이 자연스럽습니다.",
                    "suggested_text": suggested_sentence,
                    "apply_type": "replace",
                    "confidence": 0.82,
                }
            ],
            "sentence_reviews": [
                {
                    "id": "sentence-1",
                    "sentence_text": first_sentence,
                    "status": "needs_fix",
                    "category": "job_fit",
                    "label": "직무 연결 보완",
                    "good_point": "지원 의지가 분명합니다.",
                    "comment": "방향 설명보다 실제 행동과 결과를 먼저 보여 주면 덜 기계적으로 읽힙니다.",
                    "suggested_text": suggested_sentence,
                    "can_apply": True,
                    "edit_type": "replace_sentence",
                    "expected_effect": "경험의 구체성과 직무 연결성이 함께 살아납니다.",
                    "confidence": 0.82,
                }
            ],
        }
        return AIReviewResponse.model_validate(payload).model_dump()

    def _rewrite_cover_letter(self, job_role: str, keywords: list[str], scenario: str) -> str:
        role_focus = {
            "웹개발자 신입": (
                "저는 화면이 실제로 동작하기까지의 흐름을 끝까지 확인하는 태도를 강점으로 삼아 왔습니다. "
                "프로젝트에서 오류가 생겼을 때 로그, 데이터 조회, 조건문, 화면 동작 순서로 원인을 좁혔고, "
                "확인한 내용을 팀원과 공유해 같은 문제가 반복되지 않도록 정리했습니다."
            ),
            "사무직": (
                "저는 반복되는 업무일수록 기준을 먼저 정리해야 정확도가 높아진다고 생각합니다. "
                "서류 확인과 일정 조율을 맡았을 때 누락 항목을 체크리스트로 만들고, 요청 내역을 표로 남겨 "
                "담당자가 바뀌어도 같은 기준으로 처리할 수 있게 했습니다."
            ),
            "교육행정": (
                "저는 교육 운영에서 정확한 안내와 차분한 기록이 신뢰를 만든다고 배웠습니다. "
                "수강 일정과 문의 내용을 유형별로 정리하고, 담당자들이 같은 답변 기준을 사용할 수 있도록 "
                "공지 문안과 응대 흐름을 다듬었습니다."
            ),
            "마케팅": (
                "저는 감으로 문구를 정하기보다 반응을 비교하며 다음 실행을 조정하는 방식에 익숙합니다. "
                "콘텐츠별 조회와 클릭 흐름을 나누어 보고, 반응이 좋았던 표현과 그렇지 않았던 표현을 기록해 "
                "다음 캠페인의 메시지 우선순위를 다시 세웠습니다."
            ),
            "사회복지사": (
                "저는 대상자의 상황을 놓치지 않으려면 따뜻한 태도만큼 정확한 기록이 중요하다고 생각합니다. "
                "프로그램 운영 과정에서 참여자 문의와 활동 기록을 항목별로 정리했고, 후속 지원이 필요한 내용을 "
                "담당자와 공유해 지원 흐름이 끊기지 않도록 확인했습니다."
            ),
        }
        closing = {
            "career_changer": "이전 경험에서 익힌 정리와 협업 방식을 바탕으로, 새로운 직무에서도 기준을 빠르게 익히고 실행으로 증명하겠습니다.",
            "no_experience": "실무 경험은 아직 많지 않지만, 배운 내용을 바로 적용하고 피드백을 기록하는 방식으로 빠르게 성장하겠습니다.",
            "too_short": "앞으로도 맡은 일을 막연히 처리하지 않고, 확인한 근거와 결과를 남기는 사람으로 일하겠습니다.",
        }.get(scenario, "입사 후에도 문제를 넘기기보다 확인하고 기록하며, 맡은 일을 끝까지 완성하는 사람으로 일하겠습니다.")
        keyword_sentence = f"이 과정은 {keywords[0]}, {keywords[1]} 역량과 맞닿아 있으며, 제가 지원 직무에서 계속 가져가고 싶은 업무 방식입니다."
        return f"{role_focus.get(job_role, role_focus['웹개발자 신입'])} {keyword_sentence} {closing}"

    def _build_suggested_sentence(self, job_role: str, keywords: list[str], scenario: str) -> str:
        if scenario == "career_changer":
            return f"이전 활동에서 쌓은 정리와 협업 경험을 바탕으로 {job_role} 직무에 필요한 {keywords[0]} 방식을 구체적으로 익혀 왔습니다."
        if scenario == "no_experience":
            return f"실무 경험은 많지 않지만 과제와 프로젝트에서 맡은 일을 기록하고 피드백을 반영하며 {job_role} 직무의 기본기를 쌓았습니다."
        return f"저는 {job_role} 직무에서 필요한 {keywords[0]} 역량을 실제 경험 속에서 확인하고, 그 과정을 기록해 다음 실행으로 연결해 왔습니다."

    def _with_topic_particle(self, text: str) -> str:
        last = text[-1]
        code = ord(last) - ord("가")
        if 0 <= code <= 11171 and code % 28:
            return f"{text}은"
        return f"{text}는"

    def _scores_valid(self, review_result: dict) -> bool:
        try:
            AIReviewResponse.model_validate(review_result)
            return True
        except Exception:  # noqa: BLE001
            return False
