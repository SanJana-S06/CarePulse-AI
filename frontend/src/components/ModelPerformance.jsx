import React from 'react';
import PlotlyChart from './PlotlyChart';

export default function ModelPerformance({ evaluation }) {
  if (!evaluation) {
    return <div className="card">Loading ML evaluation report...</div>;
  }

  const models = evaluation.models_compared || {};
  const modelNames = Object.keys(models);
  const cal = evaluation.calibrated_production_metrics || {};
  const cm = cal.confusion_matrix || { tn: 0, fp: 0, fn: 0, tp: 0 };
  const stats = evaluation.dataset_stats || {};
  const featImp = (cal.feature_importances || []).slice(0, 12);

  const colors = ['#2563eb', '#0f766e', '#d97706'];

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">ML Model Evaluation &amp; Comparison Report</h1>
          <p className="page-subtitle">
            Genuine held-out 20% stratified test metrics from <code>{evaluation.dataset_path}</code>.
            Selected model: <strong>{evaluation.selected_model}</strong> (3-fold sigmoid calibrated).
          </p>
        </div>
      </div>

      <div className="kpi-grid">
        <div className="card">
          <div className="kpi-label">Clean Dataset Rows</div>
          <div className="kpi-value">{Number(stats.clean_rows).toLocaleString()}</div>
          <div className="kpi-note">
            From {Number(stats.raw_rows).toLocaleString()} raw rows (
            {stats.negative_lead_days_removed + stats.invalid_age_removed} invalid records removed)
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">Production ROC-AUC</div>
          <div className="kpi-value" style={{ color: '#0f766e' }}>
            {Number(cal.roc_auc).toFixed(4)}
          </div>
          <div className="kpi-note">PR-AUC: {Number(cal.pr_auc).toFixed(4)}</div>
        </div>
        <div className="card">
          <div className="kpi-label">Calibration (Brier Score)</div>
          <div className="kpi-value">{Number(cal.brier_score).toFixed(4)}</div>
          <div className="kpi-note">
            Mean pred {(cal.mean_predicted_probability * 100).toFixed(2)}% vs actual{' '}
            {(evaluation.split.test_positive_rate * 100).toFixed(2)}%
          </div>
        </div>
        <div className="card">
          <div className="kpi-label">Optimal Threshold F1</div>
          <div className="kpi-value">{Number(cal.f1_score).toFixed(4)}</div>
          <div className="kpi-note">
            Recall {(cal.recall * 100).toFixed(1)}% · Precision {(cal.precision * 100).toFixed(1)}% @{' '}
            {Number(cal.optimal_threshold).toFixed(3)}
          </div>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 20 }}>
        <h3 className="card-title">Candidate Model Comparison</h3>
        <p className="card-desc">
          Imbalance handling: {evaluation.imbalance_handling?.strategy}. XGBoost installed:{' '}
          <strong>{evaluation.xgboost_installed ? 'Yes (included)' : 'No (skipped cleanly)'}</strong>.
        </p>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>Model</th>
                <th>ROC-AUC</th>
                <th>PR-AUC</th>
                <th>F1 Score</th>
                <th>Precision</th>
                <th>Recall</th>
                <th>Accuracy</th>
                <th>Brier Score</th>
              </tr>
            </thead>
            <tbody>
              {modelNames.map((name) => {
                const m = models[name];
                const isSelected = name === evaluation.selected_model;
                return (
                  <tr key={name} style={isSelected ? { background: '#f0fdfa' } : undefined}>
                    <td style={{ fontWeight: 700 }}>
                      {name}{' '}
                      {isSelected && (
                        <span className="risk-badge risk-Low" style={{ marginLeft: 6 }}>
                          Selected
                        </span>
                      )}
                    </td>
                    <td>{Number(m.roc_auc).toFixed(4)}</td>
                    <td>{Number(m.pr_auc).toFixed(4)}</td>
                    <td>{Number(m.f1_score).toFixed(4)}</td>
                    <td>{Number(m.precision).toFixed(4)}</td>
                    <td>{Number(m.recall).toFixed(4)}</td>
                    <td>{Number(m.accuracy).toFixed(4)}</td>
                    <td>{Number(m.brier_score).toFixed(4)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="charts-grid">
        <div className="card">
          <h3 className="card-title">ROC Curve Comparison (Held-Out Test Set)</h3>
          <p className="card-desc">True Positive Rate vs. False Positive Rate across all decision thresholds</p>
          <PlotlyChart
            data={[
              ...modelNames.map((name, i) => ({
                x: models[name].roc_curve.map((pt) => pt.x),
                y: models[name].roc_curve.map((pt) => pt.y),
                type: 'scatter',
                mode: 'lines',
                name: `${name} (AUC ${models[name].roc_auc.toFixed(3)})`,
                line: { width: 2.5, color: colors[i % colors.length] },
              })),
              {
                x: [0, 1],
                y: [0, 1],
                type: 'scatter',
                mode: 'lines',
                name: 'Random Baseline',
                line: { dash: 'dash', color: '#94a3b8', width: 1.5 },
              },
            ]}
            layout={{
              xaxis: { title: 'False Positive Rate' },
              yaxis: { title: 'True Positive Rate' },
              legend: { orientation: 'h', y: -0.2 },
              margin: { t: 20, r: 20, b: 64, l: 52 },
            }}
          />
        </div>

        <div className="card">
          <h3 className="card-title">Top Predictive Features ({evaluation.selected_model})</h3>
          <p className="card-desc">Relative feature importance extracted from the fitted pipeline</p>
          <PlotlyChart
            data={[
              {
                y: [...featImp].reverse().map((f) => f.feature),
                x: [...featImp].reverse().map((f) => f.importance),
                type: 'bar',
                orientation: 'h',
                marker: { color: '#0f766e' },
              },
            ]}
            layout={{
              xaxis: { title: 'Normalized Importance' },
              margin: { t: 20, r: 20, b: 44, l: 155 },
            }}
          />
        </div>

        <div className="card">
          <h3 className="card-title">Precision-Recall Curve Comparison</h3>
          <p className="card-desc">Evaluates positive class (No-Show) detection under 20.19% class imbalance</p>
          <PlotlyChart
            data={modelNames.map((name, i) => ({
              x: models[name].pr_curve.map((pt) => pt.x),
              y: models[name].pr_curve.map((pt) => pt.y),
              type: 'scatter',
              mode: 'lines',
              name: `${name} (PR-AUC ${models[name].pr_auc.toFixed(3)})`,
              line: { width: 2.5, color: colors[i % colors.length] },
            }))}
            layout={{
              xaxis: { title: 'Recall' },
              yaxis: { title: 'Precision', range: [0, 1] },
              legend: { orientation: 'h', y: -0.2 },
              margin: { t: 20, r: 20, b: 64, l: 52 },
            }}
          />
        </div>

        <div className="card">
          <h3 className="card-title">Calibrated Confusion Matrix (Test Set)</h3>
          <p className="card-desc">
            Evaluated at CV-optimal threshold {Number(cal.optimal_threshold).toFixed(4)}
          </p>
          <PlotlyChart
            data={[
              {
                z: [
                  [cm.tn, cm.fp],
                  [cm.fn, cm.tp],
                ],
                x: ['Predicted: Show', 'Predicted: No-Show'],
                y: ['Actual: Show', 'Actual: No-Show'],
                type: 'heatmap',
                colorscale: 'Teal',
                showscale: false,
                text: [
                  [`TN: ${cm.tn}`, `FP: ${cm.fp}`],
                  [`FN: ${cm.fn}`, `TP: ${cm.tp}`],
                ],
                texttemplate: '%{text}',
                textfont: { size: 15, color: '#0f172a' },
              },
            ]}
            layout={{
              margin: { t: 24, r: 24, b: 48, l: 120 },
              yaxis: { autorange: 'reversed' },
            }}
          />
        </div>
      </div>
    </div>
  );
}
