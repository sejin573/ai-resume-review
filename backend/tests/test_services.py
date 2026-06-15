import json

from app.schemas.review import AIReviewResponse
from app.services.anonymization_service import AnonymizationService
from app.services import ai_client as ai_client_module
from app.services.ai_client import AIReviewService
from app.services.anonymizer import anonymize_text


def test_anonymize_text_masks_basic_pii():
    text = "홍길동님 연락처는 010-1234-5678, 이메일은 test@example.com, 생년월일은 1999-02-03, 주소는 서울시 강남구입니다."
    masked = anonymize_text(text)
    assert "[PHONE]" in masked
    assert "[EMAIL]" in masked
    assert "[BIRTH_DATE]" in masked
    assert "[ADDRESS]" in masked
    assert "[NAME]" in masked


def test_anonymization_service_masks_extended_patterns():
    service = AnonymizationService()
    text = (
        "가나다대학교 졸업 후 브라이트소프트에서 인턴을 했고, "
        "홈페이지는 https://fictional.example/test 이며 계좌는 123-456-789012, "
        "학번 20240001, 주민번호 비슷한 값은 900101-2345678 입니다."
    )
    masked = service.anonymize_text(text)
    assert "[URL]" in masked
    assert "[ACCOUNT]" in masked
    assert "[RRN]" in masked
    assert "[ID]" in masked


def test_mock_ai_response_matches_schema():
    service = AIReviewService()
    result, provider, model = service.review(
        resume_text="경력과 프로젝트 내용을 충분히 길게 적은 이력서 텍스트입니다." * 3,
        cover_letter_text="지원 동기와 문제 해결 경험을 충분히 길게 적은 자기소개서 텍스트입니다." * 3,
        target_job_role="백엔드 개발자",
        job_posting_text="Python, FastAPI, PostgreSQL 경험을 요구하는 채용공고 내용입니다." * 2,
        review_mode="strict",
        job_category_preset="웹개발자",
    )
    assert isinstance(result, AIReviewResponse)
    assert provider in {"mock", "openai"}
    assert model
    assert result.total_score <= 82


def test_ollama_provider_calls_local_chat_api(monkeypatch):
    captured = {}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        def read(self):
            return json.dumps({"message": {"content": "{\"summary\":\"ok\"}"}}).encode("utf-8")

    def fake_urlopen(request, timeout):
        captured["url"] = request.full_url
        captured["timeout"] = timeout
        captured["payload"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse()

    monkeypatch.setattr(ai_client_module.settings, "mock_ai_mode", False)
    monkeypatch.setattr(ai_client_module.settings, "ai_provider", "ollama")
    monkeypatch.setattr(ai_client_module.settings, "ollama_base_url", "http://127.0.0.1:11434")
    monkeypatch.setattr(ai_client_module.settings, "ollama_model", "qwen3:4b")
    monkeypatch.setattr(ai_client_module.settings, "local_ai_timeout_seconds", 12)
    monkeypatch.setattr(ai_client_module.urllib.request, "urlopen", fake_urlopen)

    service = AIReviewService()
    raw = service._call_structured_json([{"role": "user", "content": "JSON으로 답해줘"}], temperature=0.2)

    assert service.provider == "ollama"
    assert raw == "{\"summary\":\"ok\"}"
    assert captured["url"] == "http://127.0.0.1:11434/api/chat"
    assert captured["timeout"] == 12
    assert captured["payload"]["model"] == "qwen3:4b"
    assert captured["payload"]["format"] == "json"
    assert captured["payload"]["stream"] is False


def test_improved_cover_letter_rebuilds_when_model_adds_placeholder_or_artifacts():
    service = AIReviewService()
    original = (
        "1. 성장과정 및 개발자로서의 시작\n\n"
        "저는 처음부터 개발을 잘했던 사람은 아니었습니다. 오히려 처음에는 오류 하나가 나도 어디서부터 봐야 할지 몰라 오래 헤맨 적이 많았습니다. "
        "그래도 막히는 부분을 직접 찾아보고, 조금씩 해결해가면서 결과물이 동작하는 순간에 재미를 느꼈습니다. "
        "인제대학교 컴퓨터시뮬레이션학과에 재학하며 Java와 Python을 배우면서 프로그래밍의 기본기를 쌓았고, Git을 사용해 협업과 버전 관리 방식도 익혔습니다.\n\n"
        "웹 개발에 관심이 생긴 뒤에는 Java 기반 풀스택 웹개발 과정을 수강했습니다. "
        "Spring, JSP, MySQL 등을 실습하면서 화면, 서버, 데이터베이스가 따로 움직이는 것이 아니라 하나의 흐름으로 연결된다는 점을 배웠습니다. "
        "또한 OCR 프로젝트와 관리자 기능 구현을 진행하며 로그 확인과 데이터 조회를 반복했습니다."
    )
    broken = (
        "안녕하십니까 [지원자 이름]입니다. 저는 컴퓨터시뮬레이션학과를 전공으로 프로그래밍의 기초를 다졌고, "
        "Git을 사용해 협업과 버전 관리를쑈죠 ?"
    )
    review = AIReviewResponse.model_validate(
        {
            "total_score": 61,
            "scores": {
                "job_fit": 60,
                "specificity": 62,
                "achievement": 52,
                "writing_quality": 58,
                "uniqueness": 60,
                "structure": 64,
                "keyword_match": 55,
            },
            "summary": "요약",
            "problems": ["개선문 품질 확인 필요"],
            "improvement_strategy": ["전체 흐름 보완"],
            "improved_cover_letter": broken,
            "interview_questions": ["질문"],
            "missing_keywords": [],
            "strengths": ["강점"],
            "job_keywords": ["Java", "Python"],
            "rewritten_structure": [],
            "evidence_suggestions": [],
            "ats_keyword_notes": [],
            "final_review_checklist": [],
            "suggestions": [],
            "sentence_reviews": [],
        }
    )

    rebuilt = service._attach_processed_review_details(
        review,
        original,
        target_job_role="신입 웹개발자",
        review_mode="detailed",
    )

    assert "[지원자" not in rebuilt.improved_cover_letter
    assert "쑈" not in rebuilt.improved_cover_letter
    assert "?" not in rebuilt.improved_cover_letter
    assert "Java" in rebuilt.improved_cover_letter
    assert "Spring" in rebuilt.improved_cover_letter
    assert len(rebuilt.improved_cover_letter) > len(broken)


def test_improved_cover_letter_rebuild_preserves_later_original_paragraphs():
    service = AIReviewService()
    original = (
        "1. 성장과정 및 개발자로서의 시작\n\n"
        "저는 처음부터 개발을 잘했던 사람은 아니었습니다. 오히려 처음에는 오류 하나가 나도 어디서부터 봐야 할지 몰라 오래 헤맨 적이 많았습니다. "
        "그래도 막히는 부분을 직접 찾아보고, 조금씩 해결해가면서 결과물이 동작하는 순간에 재미를 느꼈습니다. "
        "인제대학교 컴퓨터시뮬레이션학과에 재학하며 Java와 Python을 배우면서 프로그래밍의 기본기를 쌓았고, Git을 사용해 협업과 버전 관리 방식도 익혔습니다.\n\n"
        "웹 개발에 관심이 생긴 뒤에는 Java 기반 풀스택 웹개발 과정을 수강했습니다. "
        "Spring, JSP, MySQL 등을 실습하면서 화면, 서버, 데이터베이스가 따로 움직이는 것이 아니라 하나의 흐름으로 연결된다는 점을 배웠습니다.\n\n"
        "2. 티엔에스아이티에서의 실무 경험\n\n"
        "처음 실무를 경험한 곳은 티엔에스아이티였습니다. 입사 당시 PHP는 처음 접하는 언어였기 때문에 솔직히 초반에는 많이 낯설었습니다. "
        "그래도 기존 코드를 읽어보고, 팀장님께 질문하고, 직접 수정해보면서 조금씩 익혀갔습니다. "
        "그렇게 사내 홈페이지를 PHP MVC 구조로 개발하는 업무를 맡으며 실무에서 코드가 어떻게 서비스로 이어지는지 배울 수 있었습니다.\n\n"
        "이후에는 부동산 계약서 자동 검토 웹서비스인 '보고또보고' 개발에도 참여했습니다. "
        "전자계약, OCR 기반 정보 추출, 관리자 기능 등을 구현했고, 클라이언트 요구사항을 실제 기능으로 반영하는 과정을 경험했습니다. "
        "막상 프로젝트를 해보니 개발은 단순히 기능을 만드는 일이 아니었습니다. 사용자가 어떤 흐름으로 서비스를 이용하는지, 어떤 부분에서 불편을 느끼는지 생각해야 했습니다."
    )
    too_short = (
        "저는 개발을 처음부터 잘했던 사람은 아니었지만, Java와 Python을 배우며 기본기를 쌓았습니다. "
        "또한 PHP MVC 구조를 접하며 실무에서 코드가 서비스로 이어지는 과정을 배웠습니다."
    )
    review = AIReviewResponse.model_validate(
        {
            "total_score": 64,
            "scores": {
                "job_fit": 63,
                "specificity": 64,
                "achievement": 55,
                "writing_quality": 66,
                "uniqueness": 62,
                "structure": 65,
                "keyword_match": 60,
            },
            "summary": "요약",
            "problems": ["뒤 문단 누락"],
            "improvement_strategy": ["원문 전체 보존"],
            "improved_cover_letter": too_short,
            "interview_questions": ["질문"],
            "missing_keywords": [],
            "strengths": ["강점"],
            "job_keywords": ["Java", "Python", "PHP"],
            "rewritten_structure": [],
            "evidence_suggestions": [],
            "ats_keyword_notes": [],
            "final_review_checklist": [],
            "suggestions": [],
            "sentence_reviews": [],
        }
    )

    rebuilt = service._attach_processed_review_details(
        review,
        original,
        target_job_role="신입 웹개발자",
        review_mode="detailed",
    )

    assert "티엔에스아이티" in rebuilt.improved_cover_letter
    assert "보고또보고" in rebuilt.improved_cover_letter
    assert "전자계약" in rebuilt.improved_cover_letter
    assert "OCR" in rebuilt.improved_cover_letter
    assert "관리자 기능" in rebuilt.improved_cover_letter
    assert len(rebuilt.improved_cover_letter.replace(" ", "")) >= int(len(original.replace(" ", "")) * 0.68)
