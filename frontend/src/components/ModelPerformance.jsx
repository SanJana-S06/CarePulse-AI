import React, { useMemo, useState } from 'react';
import PlotlyChart from './PlotlyChart';

export default function ModelPerformance({ evaluation }) {
  const [subView, setSubView] = useState('comparison'); // comparison | thresholds | calibration | shap
  const [selectedThreshIdx, setSelectedThreshIdx] = useState(null);

  const sweep = evaluation?.threshold_sweep || [];
  const activeIdx = useMemo(() => {
    if (selectedThreshIdx !== null && sweep[selectedThreshIdx]) return selectedThreshIdx;
    const optIdx = sweep.findIndex((r) => r.is_cv_optimal);
    return optIdx >= 0 ? optIdx : 0;
  }, [selectedThreshIdx, sweep]);

  if (!evaluation) {
    return <div className="card">Loading ML evaluation report...</div>;
  }

  const models = evaluation.models_compared || {};
  const modelNames = Object.keys(models);
  const cal = evaluation.calibrated_production_metrics || {};
  const cm = cal.confusion_matrix || { tn: 0, fp: 0, fn: 0, tp: 0 };
  const tuning = evaluation.tuning_summary || {};
  const calDiag = evaluation.calibration_diagram || {};
  const shapGlobal = evaluation.shap_global_summary || [];
  const activeThreshRow = sweep[activeIdx];

  const palette = ['#64748b', '#2563eb', '#f59e0b', '#0d9488'];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Model Tuning, Calibration &amp; SHAP</h1>
          <div className="page-meta tabular">
            Active: <strong>{evaluation.selected_model}</strong> ({cal.calibration_method} calibrated) · Untouched 20% Test ({evaluation.split.test_rows.toLocaleString()} rows)
          </div>
        </div>
        <div className="segmented">
          {[
            ['comparison', 'Models & PR Curve'],
            ['thresholds', 'Threshold Analysis'],
            ['calibration', 'Calibration Reliability'],
            ['shap', 'SHAP Explainability'],
          ].map(([id, label]) => (
            <button
              key={id}
              type="button"
              className={`seg-btn ${subView === id ? 'active' : ''}`}
              onClick={() => setSubView(id)}
            >
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="kpi-grid">
        <div className="card kpi-card">
          <div className="kpi-top">
            <span>Test PR-AUC (Primary)</span>
            <span className="card-tag">{evaluation.selected_model}</span>
          </div>
          <div className="kpi-value" style={{ color: '#0d9488' }}>
            {Number(cal.pr_auc).toFixed(4)}
          </div>
          <div className="kpi-sub tabular">
            <span>ROC-AUC {Number(cal.roc_auc).toFixed(4)}</span>
          </div>
        </div>

        <div className="card kpi-card">
          <div className="kpi-top">
            <span>CV Tuning Delta (PR-AUC)</span>
            <span className={`risk-badge ${tuning.promoted_over_baseline ? 'risk-Low' : 'risk-Medium'}`}>
              {tuning.promoted_over_baseline ? 'Promoted' : 'Retained'}
            </span>
          </div>
          <div className="kpi-value">
            {tuning.performed
              ? `${tuning.cv_pr_auc_delta >= 0 ? '+' : ''}${Number(tuning.cv_pr_auc_delta).toFixed(4)}`
              : 'N/A'}
          </div>
          <div className="kpi-sub tabular">
            {tuning.performed
              ? `${Number(tuning.baseline_cv_pr_auc).toFixed(4)} → ${Number(tuning.tuned_cv_pr_auc).toFixed(4)}`
              : '3-fold CV'}
          </div>
        </div>

        <div className="card kpi-card">
          <div className="kpi-top">
            <span>Calibration (Brier / ECE)</span>
            <span className="card-tag">{cal.calibration_method}</span>
          </div>
          <div className="kpi-value">{Number(cal.brier_score).toFixed(4)}</div>
          <div className="kpi-sub tabular">
            <span>ECE {Number(calDiag?.calibrated?.ece || 0).toFixed(4)}</span>
            <span>·</span>
            <span>Uncal {Number(calDiag?.uncalibrated?.brier_score || 0).toFixed(4)}</span>
          </div>
        </div>

        <div className="card kpi-card">
          <div className="kpi-top">
            <span>CV-Optimal F1</span>
            <span className="card-tag">@ {Number(cal.optimal_threshold).toFixed(3)}</span>
          </div>
          <div className="kpi-value">{Number(cal.f1_score).toFixed(4)}</div>
          <div className="kpi-sub tabular">
            <span>Recall {(cal.recall * 100).toFixed(1)}%</span>
            <span>·</span>
            <span>FPR {(cal.false_positive_rate * 100).toFixed(1)}%</span>
          </div>
        </div>
      </div>

      {subView === 'comparison' && (
        <>
          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-head">
              <h3 className="card-title">Held-Out Test Comparison</h3>
              <span className="card-tag">Selection strictly by 3-fold CV PR-AUC</span>
            </div>
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Model</th>
                    <th>CV PR-AUC</th>
                    <th>Test PR-AUC</th>
                    <th>Test ROC-AUC</th>
                    <th>F1 (Opt)</th>
                    <th>Precision</th>
                    <th>Recall</th>
                    <th>FPR</th>
                    <th>Brier</th>
                  </tr>
                </thead>
                <tbody>
                  {modelNames.map((name) => {
                    const m = models[name];
                    const isSelected = name === evaluation.selected_model;
                    return (
                      <tr key={name} style={isSelected ? { background: '#f0fdfa' } : undefined}>
                        <td style={{ fontWeight: 700 }}>
                          {name}
                          {isSelected && (
                            <span className="risk-badge risk-Low" style={{ marginLeft: 8 }}>
                              Active
                            </span>
                          )}
                        </td>
                        <td className="tabular">{Number(m.cv_pr_auc || 0).toFixed(4)}</td>
                        <td className="tabular" style={{ fontWeight: 700 }}>{Number(m.pr_auc).toFixed(4)}</td>
                        <td className="tabular">{Number(m.roc_auc).toFixed(4)}</td>
                        <td className="tabular">{Number(m.f1_score).toFixed(4)}</td>
                        <td className="tabular">{Number(m.precision).toFixed(4)}</td>
                        <td className="tabular">{Number(m.recall).toFixed(4)}</td>
                        <td className="tabular">{Number(m.false_positive_rate || 0).toFixed(4)}</td>
                        <td className="tabular">{Number(m.brier_score).toFixed(4)}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </div>

          <div className="charts-grid">
            <div className="card">
              <div className="card-head">
                <h3 className="card-title">Precision-Recall Curve</h3>
                <span className="card-tag">Imbalanced Target</span>
              </div>
              <PlotlyChart
                style={{ height: 300 }}
                data={modelNames.map((name, i) => ({
                  x: models[name].pr_curve.map((pt) => pt.x),
                  y: models[name].pr_curve.map((pt) => pt.y),
                  type: 'scatter',
                  mode: 'lines',
                  name: `${name} (${models[name].pr_auc.toFixed(3)})`,
                  line: { width: name === evaluation.selected_model ? 3 : 2, color: palette[i % palette.length] },
                }))}
                layout={{
                  xaxis: { title: 'Recall' },
                  yaxis: { title: 'Precision', range: [0, 1] },
                  legend: { orientation: 'h', y: -0.22 },
                  margin: { t: 16, r: 16, b: 68, l: 50 },
                }}
              />
            </div>

            <div className="card">
              <div className="card-head">
                <h3 className="card-title">ROC Curve Comparison</h3>
                <span className="card-tag">20% Held-Out Test</span>
              </div>
              <PlotlyChart
                style={{ height: 300 }}
                data={[
                  ...modelNames.map((name, i) => ({
                    x: models[name].roc_curve.map((pt) => pt.x),
                    y: models[name].roc_curve.map((pt) => pt.y),
                    type: 'scatter',
                    mode: 'lines',
                    name: `${name} (${models[name].roc_auc.toFixed(3)})`,
                    line: { width: name === evaluation.selected_model ? 3 : 2, color: palette[i % palette.length] },
                  })),
                  {
                    x: [0, 1],
                    y: [0, 1],
                    type: 'scatter',
                    mode: 'lines',
                    name: 'Baseline',
                    line: { dash: 'dash', color: '#94a3b8', width: 1.5 },
                  },
                ]}
                layout={{
                  xaxis: { title: 'False Positive Rate' },
                  yaxis: { title: 'True Positive Rate' },
                  legend: { orientation: 'h', y: -0.22 },
                  margin: { t: 16, r: 16, b: 68, l: 50 },
                }}
              />
            </div>
          </div>
        </>
      )}

      {subView === 'thresholds' && (
        <div className="split-grid">
          <div className="card">
            <div className="card-head">
              <h3 className="card-title">Threshold Operating Point Explorer</h3>
              {activeThreshRow && (
                <span className="risk-badge risk-Low tabular">
                  t = {activeThreshRow.threshold.toFixed(4)}
                </span>
              )}
            </div>
            {sweep.length > 0 && (
              <div style={{ marginBottom: 14 }}>
                <input
                  type="range"
                  min={0}
                  max={sweep.length - 1}
                  value={activeIdx}
                  onChange={(e) => setSelectedThreshIdx(Number(e.target.value))}
                  style={{ width: '100%', accentColor: '#0d9488' }}
                />
                {activeThreshRow && (
                  <div className="kpi-grid" style={{ gridTemplateColumns: 'repeat(4, 1fr)', marginTop: 10, marginBottom: 0 }}>
                    <div style={{ background: '#f8fafc', padding: 10, borderRadius: 8 }}>
                      <div style={{ fontSize: 11, color: '#64748b' }}>Precision</div>
                      <div className="tabular" style={{ fontWeight: 700, fontSize: 18 }}>
                        {(activeThreshRow.precision * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div style={{ background: '#f8fafc', padding: 10, borderRadius: 8 }}>
                      <div style={{ fontSize: 11, color: '#64748b' }}>Recall</div>
                      <div className="tabular" style={{ fontWeight: 700, fontSize: 18 }}>
                        {(activeThreshRow.recall * 100).toFixed(1)}%
                      </div>
                    </div>
                    <div style={{ background: '#f8fafc', padding: 10, borderRadius: 8 }}>
                      <div style={{ fontSize: 11, color: '#64748b' }}>F1-Score</div>
                      <div className="tabular" style={{ fontWeight: 700, fontSize: 18, color: '#0d9488' }}>
                        {activeThreshRow.f1_score.toFixed(4)}
                      </div>
                    </div>
                    <div style={{ background: '#f8fafc', padding: 10, borderRadius: 8 }}>
                      <div style={{ fontSize: 11, color: '#64748b' }}>False Pos Rate</div>
                      <div className="tabular" style={{ fontWeight: 700, fontSize: 18, color: '#e11d48' }}>
                        {(activeThreshRow.false_positive_rate * 100).toFixed(1)}%
                      </div>
                    </div>
                  </div>
                )}
              </div>
            )}

            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th>Threshold</th>
                    <th>Precision</th>
                    <th>Recall</th>
                    <th>F1</th>
                    <th>FPR</th>
                    <th>Flagged %</th>
                  </tr>
                </thead>
                <tbody>
                  {sweep.map((row, idx) => (
                    <tr
                      key={row.threshold}
                      onClick={() => setSelectedThreshIdx(idx)}
                      style={{
                        cursor: 'pointer',
                        background: idx === activeIdx ? '#f0fdfa' : undefined,
                      }}
                    >
                      <td className="tabular" style={{ fontWeight: 700 }}>
                        {row.threshold.toFixed(3)}
                        {row.is_cv_optimal && (
                          <span className="risk-badge risk-Low" style={{ marginLeft: 6 }}>
                            CV-Opt
                          </span>
                        )}
                      </td>
                      <td className="tabular">{row.precision.toFixed(4)}</td>
                      <td className="tabular">{row.recall.toFixed(4)}</td>
                      <td className="tabular">{row.f1_score.toFixed(4)}</td>
                      <td className="tabular">{row.false_positive_rate.toFixed(4)}</td>
                      <td className="tabular">{(row.flagged_rate * 100).toFixed(1)}%</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>

          <div className="card">
            <div className="card-head">
              <h3 className="card-title">Precision, Recall, F1 &amp; FPR Across Thresholds</h3>
            </div>
            <PlotlyChart
              style={{ height: 360 }}
              data={[
                {
                  x: sweep.map((r) => r.threshold),
                  y: sweep.map((r) => r.precision),
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: 'Precision',
                  line: { color: '#2563eb', width: 2.5 },
                },
                {
                  x: sweep.map((r) => r.threshold),
                  y: sweep.map((r) => r.recall),
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: 'Recall',
                  line: { color: '#0d9488', width: 2.5 },
                },
                {
                  x: sweep.map((r) => r.threshold),
                  y: sweep.map((r) => r.f1_score),
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: 'F1-Score',
                  line: { color: '#d97706', width: 2.5 },
                },
                {
                  x: sweep.map((r) => r.threshold),
                  y: sweep.map((r) => r.false_positive_rate),
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: 'False Positive Rate',
                  line: { color: '#e11d48', width: 2, dash: 'dot' },
                },
              ]}
              layout={{
                xaxis: { title: 'Probability Threshold' },
                yaxis: { title: 'Metric Value', range: [0, 1] },
                legend: { orientation: 'h', y: -0.2 },
                margin: { t: 16, r: 16, b: 68, l: 50 },
              }}
            />
          </div>
        </div>
      )}

      {subView === 'calibration' && (
        <div className="charts-grid">
          <div className="card">
            <div className="card-head">
              <h3 className="card-title">Calibration Reliability Diagram (10 Quantile Bins)</h3>
              <span className="card-tag">
                ECE {Number(calDiag?.calibrated?.ece || 0).toFixed(4)}
              </span>
            </div>
            <PlotlyChart
              style={{ height: 320 }}
              data={[
                {
                  x: [0, 1],
                  y: [0, 1],
                  type: 'scatter',
                  mode: 'lines',
                  name: 'Perfect Calibration',
                  line: { dash: 'dash', color: '#94a3b8', width: 1.5 },
                },
                {
                  x: (calDiag?.uncalibrated?.bins || []).map((b) => b.mean_predicted_prob),
                  y: (calDiag?.uncalibrated?.bins || []).map((b) => b.observed_noshow_rate),
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: `Uncalibrated (Brier ${calDiag?.uncalibrated?.brier_score})`,
                  line: { color: '#f59e0b', width: 2 },
                },
                {
                  x: (calDiag?.calibrated?.bins || []).map((b) => b.mean_predicted_prob),
                  y: (calDiag?.calibrated?.bins || []).map((b) => b.observed_noshow_rate),
                  type: 'scatter',
                  mode: 'lines+markers',
                  name: `Calibrated (${cal.calibration_method}, Brier ${calDiag?.calibrated?.brier_score})`,
                  line: { color: '#0d9488', width: 3 },
                },
              ]}
              layout={{
                xaxis: { title: 'Mean Predicted No-Show Probability', range: [0, 0.85] },
                yaxis: { title: 'Observed No-Show Fraction', range: [0, 0.85] },
                legend: { orientation: 'h', y: -0.22 },
                margin: { t: 16, r: 16, b: 68, l: 52 },
              }}
            />
          </div>

          <div className="card">
            <div className="card-head">
              <h3 className="card-title">Test Confusion Matrix</h3>
              <span className="card-tag">@ {Number(cal.optimal_threshold).toFixed(4)}</span>
            </div>
            <PlotlyChart
              style={{ height: 320 }}
              data={[
                {
                  z: [
                    [cm.tn, cm.fp],
                    [cm.fn, cm.tp],
                  ],
                  x: ['Pred: Show', 'Pred: No-Show'],
                  y: ['Actual: Show', 'Actual: No-Show'],
                  type: 'heatmap',
                  colorscale: 'Teal',
                  showscale: false,
                  text: [
                    [`TN ${cm.tn.toLocaleString()}`, `FP ${cm.fp.toLocaleString()}`],
                    [`FN ${cm.fn.toLocaleString()}`, `TP ${cm.tp.toLocaleString()}`],
                  ],
                  texttemplate: '%{text}',
                  textfont: { size: 14, color: '#0f172a' },
                },
              ]}
              layout={{
                yaxis: { autorange: 'reversed' },
                margin: { t: 20, r: 20, b: 44, l: 115 },
              }}
            />
          </div>
        </div>
      )}

      {subView === 'shap' && (
        <div className="charts-grid">
          <div className="card">
            <div className="card-head">
              <h3 className="card-title">Global TreeSHAP Feature Impact</h3>
              <span className="card-tag">Mean |SHAP| (Log-Odds)</span>
            </div>
            <PlotlyChart
              style={{ height: 330 }}
              data={[
                {
                  y: [...shapGlobal].reverse().map((s) => s.feature),
                  x: [...shapGlobal].reverse().map((s) => s.mean_abs_shap),
                  type: 'bar',
                  orientation: 'h',
                  marker: { color: '#0d9488' },
                  text: [...shapGlobal].reverse().map((s) => `${s.relative_share_pct}%`),
                  textposition: 'outside',
                },
              ]}
              layout={{
                xaxis: { title: 'Mean |SHAP Value|' },
                margin: { t: 16, r: 36, b: 44, l: 180 },
              }}
            />
          </div>

          <div className="card">
            <div className="card-head">
              <h3 className="card-title">SHAP Direction: High-Risk vs. Low-Risk Visits</h3>
            </div>
            <PlotlyChart
              style={{ height: 330 }}
              data={[
                {
                  y: [...shapGlobal].reverse().map((s) => s.feature),
                  x: [...shapGlobal].reverse().map((s) => s.mean_shap_high_risk),
                  type: 'bar',
                  orientation: 'h',
                  name: 'High-Risk Group Mean SHAP',
                  marker: { color: '#e11d48' },
                },
                {
                  y: [...shapGlobal].reverse().map((s) => s.feature),
                  x: [...shapGlobal].reverse().map((s) => s.mean_shap_low_risk),
                  type: 'bar',
                  orientation: 'h',
                  name: 'Low-Risk Group Mean SHAP',
                  marker: { color: '#2563eb' },
                },
              ]}
              layout={{
                barmode: 'group',
                xaxis: { title: 'Mean SHAP Contribution (Log-Odds)', zeroline: true },
                legend: { orientation: 'h', y: 1.12 },
                margin: { t: 32, r: 16, b: 44, l: 180 },
              }}
            />
          </div>
        </div>
      )}
    </div>
  );
}
