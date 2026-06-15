import Badge from "./Badge";
import ProgressBar from "./ProgressBar";

function formatKeywordCoverage(metrics) {
  if (metrics.keywordCoverage === null) return "채용공고 없음";
  return `${metrics.matchedKeywordCount}/${metrics.totalKeywordCount}`;
}

export default function SubmissionReadinessPanel({ readiness, compact = false }) {
  if (!readiness) return null;

  const pendingItems = readiness.checklist.filter((item) => !item.done);

  return (
    <section className={compact ? "submission-readiness compact" : "submission-readiness"}>
      <div className="submission-readiness-head">
        <div>
          <span className="dock-eyebrow">제출 준비도</span>
          <h3>{readiness.level}</h3>
          <p>{readiness.summary}</p>
        </div>
        <div
          className="readiness-score-ring"
          style={{ "--readiness-progress": `${readiness.score}%` }}
          aria-label={`제출 준비도 ${readiness.score}점`}
        >
          <strong>{readiness.score}</strong>
          <span>점</span>
        </div>
      </div>

      <ProgressBar label="준비도 점수" value={readiness.score} />

      <div className="readiness-metrics-grid">
        <div>
          <span>본문</span>
          <strong>{readiness.metrics.characters}자</strong>
        </div>
        <div>
          <span>문장</span>
          <strong>{readiness.metrics.sentences}개</strong>
        </div>
        <div>
          <span>키워드</span>
          <strong>{formatKeywordCoverage(readiness.metrics)}</strong>
        </div>
        <div>
          <span>보완 문장</span>
          <strong>{readiness.metrics.needsFixCount}개</strong>
        </div>
      </div>

      <div className="readiness-checklist">
        {readiness.checklist.map((item) => (
          <div key={item.id} className={item.done ? "readiness-check done" : "readiness-check"}>
            <span aria-hidden="true">{item.done ? "✓" : "!"}</span>
            <div>
              <strong>{item.label}</strong>
              {!item.done ? <p>{item.guidance}</p> : null}
            </div>
          </div>
        ))}
      </div>

      {readiness.keywords.length ? (
        <div className="readiness-keywords">
          <span>채용공고 키워드</span>
          <div className="keyword-chip-row">
            {readiness.keywords.map((keyword) => (
              <Badge key={keyword} tone={readiness.matchedKeywords.includes(keyword) ? "success" : "neutral"}>
                {keyword}
              </Badge>
            ))}
          </div>
        </div>
      ) : null}

      {pendingItems.length > 0 && compact ? (
        <p className="readiness-next-action">우선 보완: {pendingItems[0].label}</p>
      ) : null}
    </section>
  );
}
