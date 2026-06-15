import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../api/client";
import Layout from "../components/Layout";

function groupCount(items, keyFn) {
  return items.reduce((acc, item) => {
    const key = keyFn(item);
    acc[key] = (acc[key] || 0) + 1;
    return acc;
  }, {});
}

export default function AdminTrainingExportPage() {
  const [response, setResponse] = useState(null);
  const [corpusReport, setCorpusReport] = useState(null);
  const [loading, setLoading] = useState(true);
  const [exporting, setExporting] = useState(false);
  const [exportResult, setExportResult] = useState(null);
  const [error, setError] = useState("");

  const loadSamples = async () => {
    setLoading(true);
    try {
      const data = await api.getTrainingSamples();
      const report = await api.getTrainingCorpusReport(10000);
      setResponse(data);
      setCorpusReport(report);
      setError("");
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSamples();
  }, []);

  const samples = response?.samples || [];

  const summary = useMemo(() => {
    const blockedSamples = samples.filter((sample) => !sample.valid_for_export);
    const blockedReasons = blockedSamples.flatMap((sample) => sample.validation_errors);
    return {
      total: response?.total_samples || 0,
      ready: response?.exportable_samples || 0,
      blocked: blockedSamples.length,
      bySourceType: groupCount(samples, (sample) => sample.source_type || "unknown"),
      byJobRole: groupCount(samples, (sample) => sample.job_role || "unknown"),
      byQualityStatus: groupCount(samples, (sample) => sample.quality_status || "unknown"),
      blockedReasons: groupCount(blockedReasons, (item) => item),
    };
  }, [response, samples]);

  const handleExport = async () => {
    setExporting(true);
    setError("");
    try {
      const result = await api.exportCuratedTrainingJsonl();
      setExportResult(result);
      await loadSamples();
    } catch (err) {
      setError(err.message);
    } finally {
      setExporting(false);
    }
  };

  return (
    <Layout title="학습 데이터 export" subtitle="사람 검토가 끝난 샘플만 curated JSONL로 내보냅니다.">
      <div className="actions-row page-actions">
        <Link to="/admin/training-samples">샘플 검토로 이동</Link>
      </div>
      <section className="stats-grid">
        <div className="panel stat-panel">
          <span>전체 training samples</span>
          <strong>{summary.total}</strong>
        </div>
        <div className="panel stat-panel">
          <span>export-ready samples</span>
          <strong>{summary.ready}</strong>
        </div>
        <div className="panel stat-panel">
          <span>blocked samples</span>
          <strong>{summary.blocked}</strong>
        </div>
        <div className="panel stat-panel">
          <span>10,000 목표 달성률</span>
          <strong>{corpusReport ? `${corpusReport.readiness_percent}%` : "-"}</strong>
        </div>
      </section>

      {loading ? <p>Export 현황을 불러오는 중입니다...</p> : null}
      {error ? <div className="error-box">{error}</div> : null}

      {!loading ? (
        <>
          {corpusReport ? (
            <section className="panel">
              <div className="section-header">
                <div>
                  <h2>10,000건 학습 코퍼스 준비도</h2>
                  <p className="muted">
                    합법 출처, 개인정보 위험, 사람 검수 상태를 기준으로 실제 export 가능한 샘플만 집계합니다.
                  </p>
                </div>
                <span className={`status-pill ${corpusReport.ready_for_target_training ? "reviewed" : "draft"}`}>
                  {corpusReport.ready_for_target_training ? "ready" : "not ready"}
                </span>
              </div>
              <div className="detail-grid top-gap">
                <div>
                  <span className="detail-label">exportable / target</span>
                  <strong>
                    {corpusReport.exportable_samples} / {corpusReport.target_sample_count}
                  </strong>
                </div>
                <div>
                  <span className="detail-label">remaining gap</span>
                  <strong>{corpusReport.exportable_gap}</strong>
                </div>
                <div>
                  <span className="detail-label">human reviewed</span>
                  <strong>{corpusReport.reviewed_samples}</strong>
                </div>
                <div>
                  <span className="detail-label">high PII risk</span>
                  <strong>{corpusReport.high_pii_risk_samples}</strong>
                </div>
                <div>
                  <span className="detail-label">real user data</span>
                  <strong>{corpusReport.real_user_samples}</strong>
                </div>
                <div>
                  <span className="detail-label">synthetic / seed</span>
                  <strong>{corpusReport.synthetic_or_seed_samples}</strong>
                </div>
              </div>

              <div className="results-layout top-gap">
                <section className="soft-card">
                  <h3>Blockers</h3>
                  {corpusReport.blockers.length ? (
                    <ul className="compact-list">
                      {corpusReport.blockers.map((item) => (
                        <li key={item}>{item}</li>
                      ))}
                    </ul>
                  ) : (
                    <p className="muted">현재 막는 요소가 없습니다.</p>
                  )}
                </section>
                <section className="soft-card">
                  <h3>Recommendations</h3>
                  <ul className="compact-list">
                    {corpusReport.recommendations.map((item) => (
                      <li key={item}>{item}</li>
                    ))}
                  </ul>
                </section>
                <section className="soft-card">
                  <h3>Source breakdown</h3>
                  <ul className="compact-list">
                    {corpusReport.source_breakdown.map((item) => (
                      <li key={item.source_type}>
                        {item.source_type}: {item.exportable_samples}/{item.total_samples} exportable
                      </li>
                    ))}
                  </ul>
                </section>
              </div>
            </section>
          ) : null}

          <section className="panel">
            <div className="section-header">
              <h2>Export 실행</h2>
              <button className="primary-button" disabled={exporting} onClick={handleExport}>
                {exporting ? "Export 중..." : "Export curated training JSONL"}
              </button>
            </div>
            {exportResult ? (
              <div className="detail-grid top-gap">
                <div>
                  <span className="detail-label">file_path</span>
                  <strong className="text-break">{exportResult.file_path}</strong>
                </div>
                <div>
                  <span className="detail-label">exported_count</span>
                  <strong>{exportResult.exported_count}</strong>
                </div>
                <div>
                  <span className="detail-label">skipped_count</span>
                  <strong>{exportResult.skipped_count}</strong>
                </div>
              </div>
            ) : (
              <p className="muted">아직 export를 실행하지 않았습니다.</p>
            )}
          </section>

          <div className="results-layout">
            <section className="panel">
              <h2>Blocked reasons summary</h2>
              {Object.keys(summary.blockedReasons).length === 0 ? (
                <p className="muted">현재 막힌 샘플이 없습니다.</p>
              ) : (
                <ul className="compact-list">
                  {Object.entries(summary.blockedReasons).map(([reason, count]) => (
                    <li key={reason}>
                      {reason} ({count})
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="panel">
              <h2>Count by source_type</h2>
              <ul className="compact-list">
                {Object.entries(summary.bySourceType).map(([value, count]) => (
                  <li key={value}>
                    {value}: {count}
                  </li>
                ))}
              </ul>
            </section>

            <section className="panel">
              <h2>Count by job_role</h2>
              <ul className="compact-list">
                {Object.entries(summary.byJobRole).map(([value, count]) => (
                  <li key={value}>
                    {value}: {count}
                  </li>
                ))}
              </ul>
            </section>

            <section className="panel">
              <h2>Count by quality_status</h2>
              <ul className="compact-list">
                {Object.entries(summary.byQualityStatus).map(([value, count]) => (
                  <li key={value}>
                    {value}: {count}
                  </li>
                ))}
              </ul>
            </section>
          </div>
        </>
      ) : null}
    </Layout>
  );
}
