import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import Layout from "../components/Layout";

function percent(value, total) {
  if (!total) return 0;
  return Math.min(100, Math.round((value / total) * 100));
}

function formatNumber(value) {
  return new Intl.NumberFormat("ko-KR").format(value || 0);
}

function PipelineStep({ index, title, description, value, total, actionTo, actionLabel }) {
  const progress = total ? percent(value, total) : value ? 100 : 0;

  return (
    <article className="training-pipeline-step">
      <div className="pipeline-step-index">{index}</div>
      <div className="pipeline-step-body">
        <div className="pipeline-step-head">
          <div>
            <h3>{title}</h3>
            <p>{description}</p>
          </div>
          <strong>{total ? `${formatNumber(value)} / ${formatNumber(total)}` : formatNumber(value)}</strong>
        </div>
        <div className="pipeline-progress" aria-label={`${title} 진행률`}>
          <span style={{ width: `${progress}%` }} />
        </div>
        {actionTo ? <Link to={actionTo}>{actionLabel}</Link> : null}
      </div>
    </article>
  );
}

function countBy(items, keyFn) {
  return items.reduce((acc, item) => {
    const key = keyFn(item) || "미분류";
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
}

export default function AdminTrainingPipelinePage() {
  const [data, setData] = useState({ sources: [], documents: [], samples: [], report: null });
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    let ignore = false;

    async function load() {
      setLoading(true);
      try {
        const [sources, documents, sampleResponse, report] = await Promise.all([
          api.getDataSources(),
          api.getImportedDocuments(),
          api.getTrainingSamples(),
          api.getTrainingCorpusReport(10000),
        ]);
        if (!ignore) {
          setData({ sources, documents, samples: sampleResponse.samples || [], report });
          setError("");
        }
      } catch (err) {
        if (!ignore) setError(err.message);
      } finally {
        if (!ignore) setLoading(false);
      }
    }

    load();
    return () => {
      ignore = true;
    };
  }, []);

  const summary = useMemo(() => {
    const approvedSources = data.sources.filter((source) => source.license_status === "approved" && source.is_active);
    const anonymizedDocs = data.documents.filter((document) => document.import_status === "anonymized");
    const reviewedSamples = data.samples.filter((sample) => sample.reviewed_by_human);
    const exportableSamples = data.samples.filter((sample) => sample.valid_for_export);
    const realUserSamples = data.samples.filter((sample) => sample.contains_real_user_data);

    return {
      approvedSources,
      anonymizedDocs,
      reviewedSamples,
      exportableSamples,
      realUserSamples,
      sourceMix: countBy(data.samples, (sample) => sample.source_type),
      qualityMix: countBy(data.samples, (sample) => sample.quality_status),
      recentSamples: [...data.samples]
        .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
        .slice(0, 6),
    };
  }, [data]);

  return (
    <Layout
      title="학습 파이프라인"
      subtitle="실제 자기소개서가 어떤 절차로 익명화, 검수, 학습 데이터 export까지 이어지는지 확인합니다."
    >
      {loading ? <p>학습 파이프라인을 불러오는 중입니다...</p> : null}
      {error ? <div className="error-box">{error}</div> : null}

      {!loading && !error ? (
        <>
          <section className="training-pipeline-hero">
            <div>
              <span>Training Corpus</span>
              <h2>{data.report?.readiness_percent ?? 0}% 준비됨</h2>
              <p>
                export 가능한 샘플 {formatNumber(summary.exportableSamples.length)}개를 기준으로 학습 데이터셋 상태를 계산합니다.
                개인정보 위험, 출처 승인, 사람 검수 여부가 모두 통과되어야 실제 학습 후보에 들어갑니다.
              </p>
            </div>
            <div className="pipeline-hero-metrics">
              <div>
                <span>전체 샘플</span>
                <strong>{formatNumber(data.samples.length)}</strong>
              </div>
              <div>
                <span>사람 검수</span>
                <strong>{formatNumber(summary.reviewedSamples.length)}</strong>
              </div>
              <div>
                <span>Export 가능</span>
                <strong>{formatNumber(summary.exportableSamples.length)}</strong>
              </div>
            </div>
          </section>

          <section className="training-pipeline-grid">
            <PipelineStep
              index="01"
              title="출처 등록"
              description="관리자가 허용된 데이터 출처와 라이선스 상태를 먼저 등록합니다."
              value={summary.approvedSources.length}
              total={data.sources.length}
              actionTo="/admin/data-sources"
              actionLabel="데이터 소스 보기"
            />
            <PipelineStep
              index="02"
              title="문서 수집"
              description="CSV, JSONL, 승인 URL에서 자기소개서 문서를 가져옵니다."
              value={data.documents.length}
              actionTo="/admin/data-sources"
              actionLabel="Import 관리"
            />
            <PipelineStep
              index="03"
              title="익명화"
              description="실명, 연락처, 민감 정보 위험을 낮춘 뒤 샘플 생성 대상으로 넘깁니다."
              value={summary.anonymizedDocs.length}
              total={data.documents.length}
            />
            <PipelineStep
              index="04"
              title="샘플 검수"
              description="입력과 출력 품질을 사람이 확인하고 학습에 쓸 수 있는 형태로 확정합니다."
              value={summary.reviewedSamples.length}
              total={data.samples.length}
              actionTo="/admin/training-samples"
              actionLabel="샘플 검수"
            />
            <PipelineStep
              index="05"
              title="Export 후보"
              description="출처, 품질, 개인정보 검사를 통과한 샘플만 학습 데이터로 내보냅니다."
              value={summary.exportableSamples.length}
              total={data.samples.length}
              actionTo="/admin/training-export"
              actionLabel="Export 현황"
            />
          </section>

          <div className="training-insight-grid">
            <section className="panel">
              <div className="section-header">
                <h2>출처 구성</h2>
              </div>
              <ul className="pipeline-breakdown-list">
                {Object.entries(summary.sourceMix).map(([label, count]) => (
                  <li key={label}>
                    <span>{label}</span>
                    <strong>{formatNumber(count)}</strong>
                  </li>
                ))}
              </ul>
            </section>

            <section className="panel">
              <div className="section-header">
                <h2>품질 상태</h2>
              </div>
              <ul className="pipeline-breakdown-list">
                {Object.entries(summary.qualityMix).map(([label, count]) => (
                  <li key={label}>
                    <span>{label}</span>
                    <strong>{formatNumber(count)}</strong>
                  </li>
                ))}
              </ul>
            </section>

            <section className="panel">
              <div className="section-header">
                <h2>최근 샘플</h2>
                <Link to="/admin/training-samples">전체 보기</Link>
              </div>
              <div className="pipeline-recent-list">
                {summary.recentSamples.map((sample) => (
                  <Link key={sample.sample_id} to={`/admin/training-samples/${sample.sample_id}`}>
                    <span>{sample.job_role || "직무 미입력"}</span>
                    <strong>{sample.total_score}점</strong>
                    <em>{sample.valid_for_export ? "export 가능" : "검수 필요"}</em>
                  </Link>
                ))}
                {!summary.recentSamples.length ? <p className="muted">아직 생성된 학습 샘플이 없습니다.</p> : null}
              </div>
            </section>
          </div>
        </>
      ) : null}
    </Layout>
  );
}
