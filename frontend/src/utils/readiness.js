const DEFAULT_STOP_WORDS = new Set([
  "관련",
  "경험",
  "업무",
  "지원",
  "채용",
  "가능",
  "이상",
  "관리",
  "자기",
  "소개서",
  "이해",
  "역량",
  "담당",
  "통해",
  "위해",
  "대한",
  "있는",
  "합니다",
  "했습니다",
  "그리고",
  "또는",
  "및",
]);

const ACTION_PATTERNS = /개선|구축|분석|설계|운영|협업|해결|도입|자동화|기획|관리|정리|개발|검증|최적화|제안|교육|대응/;
const RESULT_PATTERNS = /성과|결과|향상|감소|증가|달성|완료|개선|절감|전환|합격|수상|매출|효율|만족|기여/;
const ROLE_PATTERNS = /맡|담당|역할|책임|주도|참여|리드|운영|관리/;
const NUMBER_PATTERNS = /(\d+([.,]\d+)?\s?(%|명|건|회|개월|년|주|일|시간|만원|원|배|개|팀|명분|점))|[0-9]/;

export function extractKeywordHints(text = "", limit = 8) {
  const counts = new Map();
  const tokens = text
    .replace(/[^\p{L}\p{N}\s#+.]/gu, " ")
    .split(/\s+/)
    .map((token) => token.trim())
    .filter((token) => token.length >= 2 && !DEFAULT_STOP_WORDS.has(token));

  tokens.forEach((token) => {
    counts.set(token, (counts.get(token) || 0) + 1);
  });

  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1] || a[0].localeCompare(b[0]))
    .slice(0, limit)
    .map(([keyword]) => keyword);
}

function includesKeyword(text, keyword) {
  return text.toLocaleLowerCase().includes(keyword.toLocaleLowerCase());
}

function clampScore(value) {
  return Math.max(0, Math.min(100, Math.round(value)));
}

function buildChecklistItem(id, label, done, guidance) {
  return { id, label, done: Boolean(done), guidance };
}

export function assessSubmissionReadiness({
  coverLetterText = "",
  resumeText = "",
  jobPostingText = "",
  targetJobRole = "",
  reviewResult = null,
} = {}) {
  const coverLetter = coverLetterText.trim();
  const resume = resumeText.trim();
  const jobPosting = jobPostingText.trim();
  const combinedApplicantText = `${coverLetter}\n${resume}`;
  const combinedLower = combinedApplicantText.toLocaleLowerCase();
  const paragraphs = coverLetter.split(/\n\s*\n/).map((item) => item.trim()).filter(Boolean);
  const sentenceCount = (coverLetter.match(/[^.!?\n。！？]+(?:[.!?。！？]+|$)/g) || []).filter((item) => item.trim()).length;
  const hasNumbers = NUMBER_PATTERNS.test(combinedApplicantText);
  const hasRole = ROLE_PATTERNS.test(combinedApplicantText);
  const hasAction = ACTION_PATTERNS.test(combinedApplicantText);
  const hasResult = RESULT_PATTERNS.test(combinedApplicantText);
  const keywords = extractKeywordHints(jobPosting, 8);
  const matchedKeywords = keywords.filter((keyword) => includesKeyword(combinedLower, keyword));
  const missingKeywords = keywords.filter((keyword) => !includesKeyword(combinedLower, keyword));
  const keywordCoverage = keywords.length ? matchedKeywords.length / keywords.length : null;
  const aiScore = reviewResult?.total_score;
  const problemsCount = reviewResult?.problems?.length || 0;
  const needsFixCount = (reviewResult?.sentence_reviews || []).filter((item) => item.status === "needs_fix" || item.status === "risky").length;

  const lengthScore = coverLetter.length >= 700 ? 18 : coverLetter.length >= 450 ? 15 : coverLetter.length >= 250 ? 10 : coverLetter.length >= 80 ? 6 : 0;
  const contextScore = (targetJobRole.trim() ? 8 : 0) + (resume.length >= 40 ? 6 : 0) + (jobPosting.length >= 80 ? 6 : 0);
  const evidenceScore = (hasNumbers ? 10 : 0) + (hasRole ? 6 : 0) + (hasAction ? 6 : 0) + (hasResult ? 6 : 0);
  const structureScore = (paragraphs.length >= 3 ? 10 : paragraphs.length >= 2 ? 7 : 3) + (sentenceCount >= 6 ? 6 : sentenceCount >= 3 ? 4 : 1);
  const keywordScore = keywordCoverage === null ? 8 : Math.round(keywordCoverage * 16);
  const reviewScore = Number.isFinite(aiScore) ? Math.round(aiScore * 0.14) : 6;
  const riskPenalty = Math.min(12, problemsCount * 2 + needsFixCount);
  const score = clampScore(lengthScore + contextScore + evidenceScore + structureScore + keywordScore + reviewScore - riskPenalty);

  const checklist = [
    buildChecklistItem("cover_letter", "자기소개서 본문", coverLetter.length >= 250, "최소 250자 이상으로 경험의 맥락을 확보하세요."),
    buildChecklistItem("target_role", "지원 직무 명시", Boolean(targetJobRole.trim()), "지원 직무를 넣으면 직무 적합도 평가가 선명해집니다."),
    buildChecklistItem("evidence", "수치/기간 근거", hasNumbers, "기간, 건수, 비율, 인원 같은 증거를 한 문장 이상 넣어 보세요."),
    buildChecklistItem("role_action_result", "역할-행동-결과", hasRole && hasAction && hasResult, "내 역할, 실행한 행동, 달라진 결과가 같이 보여야 합니다."),
    buildChecklistItem("job_keywords", "채용공고 키워드", keywordCoverage === null || keywordCoverage >= 0.45, "채용공고 핵심 단어를 본문 또는 이력 요약에 자연스럽게 반영하세요."),
    buildChecklistItem("ai_risk", "AI 보완 리스크", !reviewResult || (problemsCount <= 3 && needsFixCount <= 3), "보완 포인트와 위험 문장을 먼저 처리하면 제출 안정성이 올라갑니다."),
  ];

  const level = score >= 82 ? "제출 안정권" : score >= 65 ? "보완 후 제출" : score >= 45 ? "핵심 보완 필요" : "초안 단계";
  const summary =
    score >= 82
      ? "직무 맥락과 근거가 충분합니다. 마지막으로 표현만 다듬으면 좋습니다."
      : score >= 65
        ? "제출 흐름은 갖췄습니다. 빠진 근거와 키워드를 보강하면 더 단단해집니다."
        : score >= 45
          ? "기본 뼈대는 있습니다. 역할, 행동, 결과가 드러나는 문장을 우선 추가해 주세요."
          : "아직 초안에 가깝습니다. 직무, 경험, 성과를 분리해서 먼저 채워 보세요.";

  return {
    score,
    level,
    summary,
    checklist,
    metrics: {
      characters: coverLetter.length,
      paragraphs: paragraphs.length,
      sentences: sentenceCount,
      keywordCoverage,
      matchedKeywordCount: matchedKeywords.length,
      totalKeywordCount: keywords.length,
      aiScore: Number.isFinite(aiScore) ? aiScore : null,
      needsFixCount,
    },
    keywords,
    matchedKeywords,
    missingKeywords,
  };
}
