import assert from "node:assert/strict";
import test from "node:test";

import { assessSubmissionReadiness, extractKeywordHints } from "./readiness.js";

test("extractKeywordHints removes common filler words and ranks repeated terms", () => {
  const keywords = extractKeywordHints("React 개발 개발 API 운영 채용 관련 업무 React", 3);

  assert.deepEqual(new Set(keywords.slice(0, 2)), new Set(["React", "개발"]));
  assert.equal(keywords.includes("채용"), false);
});

test("assessSubmissionReadiness rewards evidence and keyword coverage", () => {
  const readiness = assessSubmissionReadiness({
    coverLetterText:
      "저는 결제 API 개발 프로젝트에서 백엔드 역할을 맡았습니다. 장애 로그를 분석하고 재시도 로직을 개선해 실패율을 12% 줄였습니다.\n\n운영팀과 협업해 문의 30건을 유형별로 정리했고, 배포 후 처리 시간을 2시간 단축했습니다.",
    resumeText: "Node.js, React, SQL 기반 서비스 개발 경험이 있습니다.",
    jobPostingText: "백엔드 개발 API 운영 SQL 협업 장애 분석",
    targetJobRole: "백엔드 개발자",
    reviewResult: { total_score: 88, problems: [], sentence_reviews: [] },
  });

  assert.ok(readiness.score >= 80);
  assert.equal(readiness.metrics.matchedKeywordCount, readiness.metrics.totalKeywordCount);
  assert.equal(readiness.checklist.find((item) => item.id === "evidence").done, true);
});

test("assessSubmissionReadiness highlights missing context for short drafts", () => {
  const readiness = assessSubmissionReadiness({
    coverLetterText: "열심히 하겠습니다.",
    jobPostingText: "마케팅 콘텐츠 데이터 분석 캠페인 운영",
  });

  assert.ok(readiness.score < 45);
  assert.equal(readiness.checklist.find((item) => item.id === "cover_letter").done, false);
  assert.ok(readiness.missingKeywords.includes("마케팅"));
});
