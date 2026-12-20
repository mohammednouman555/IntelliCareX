
import { useCallback, useEffect, useMemo, useState } from 'react'

import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { explainabilityApi } from '../services/api'

import type {
  ExplainabilityResponse,
  ForecastExplanation,
} from '../types/explainability'

function finiteNumber(value: number | null | undefined): number {
  return typeof value === 'number' && Number.isFinite(value) ? value : 0
}

function formatNumber(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    maximumFractionDigits: 3,
  }).format(value)
}

function formatDate(value: string, options?: Intl.DateTimeFormatOptions): string {
  const parsed = new Date(value)

  if (Number.isNaN(parsed.getTime())) {
    return value
  }

  return parsed.toLocaleDateString(
    'en-IN',
    options ?? { day: '2-digit', month: 'short', year: 'numeric' },
  )
}

function isSyntheticSource(source: string): boolean {
  return source.toLowerCase().includes('synthetic')
}

function validateResponse(value: ExplainabilityResponse): string | null {
  if (!value || typeof value !== 'object') {
    return 'The explainability API returned an invalid response.'
  }

  if (
    !value.summary ||
    !Array.isArray(value.summary.feature_importance) ||
    !Array.isArray(value.forecast_explanations)
  ) {
    return 'The response is missing feature importance or forecast explanations.'
  }

  const invalidImportance = value.summary.feature_importance.some(
    (item) =>
      !item ||
      typeof item.feature !== 'string' ||
      !Number.isFinite(item.value),
  )

  if (invalidImportance) {
    return 'The API returned invalid global feature-importance values.'
  }

  const invalidForecast = value.forecast_explanations.some(
    (item) =>
      !item ||
      typeof item.date !== 'string' ||
      !Number.isFinite(item.prediction) ||
      !Number.isFinite(item.base_value) ||
      !Array.isArray(item.top_factors) ||
      item.top_factors.some(
        (factor) =>
          !factor ||
          typeof factor.feature !== 'string' ||
          !Number.isFinite(factor.value) ||
          !Number.isFinite(factor.shap_value),
      ),
  )

  if (invalidForecast) {
    return 'The API returned an invalid individual prediction explanation.'
  }

  return null
}

function EmptyState({ message }: { message: string }) {
  return (
    <div className="workforce-empty" role="status">
      <p>{message}</p>
    </div>
  )
}

export default function ExplainableAIPage() {
  const [data, setData] = useState<ExplainabilityResponse | null>(null)
  const [selectedIndex, setSelectedIndex] = useState(0)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  const loadExplainability = useCallback(async () => {
    setLoading(true)
    setError(null)

    try {
      const result = await explainabilityApi.demand()
      const validationError = validateResponse(result)

      if (validationError) {
        throw new Error(validationError)
      }

      setData(result)
      setSelectedIndex(0)
    } catch (err) {
      console.error('Explainability loading error:', err)
      setError(
        err instanceof Error
          ? err.message
          : 'Unable to load explainability analysis.',
      )
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    const timeoutId = window.setTimeout(() => {
      void loadExplainability()
    }, 0)
    return () => window.clearTimeout(timeoutId)
  }, [loadExplainability])

  const selectedForecast: ForecastExplanation | null =
    data?.forecast_explanations[selectedIndex] ?? null

  const importanceData = useMemo(() => {
    if (!data) {
      return []
    }

    return data.summary.feature_importance
      .map((item) => ({
        feature: item.feature,
        importance: Math.max(0, finiteNumber(item.value)),
      }))
      .sort((a, b) => b.importance - a.importance)
  }, [data])

  const factorData = useMemo(() => {
    if (!selectedForecast) {
      return []
    }

    return selectedForecast.top_factors
      .map((item) => ({
        feature: item.feature,
        shap: finiteNumber(item.shap_value),
        featureValue: finiteNumber(item.value),
        impact: item.impact,
      }))
      .sort((a, b) => Math.abs(b.shap) - Math.abs(a.shap))
  }, [selectedForecast])

  if (!data && loading) {
    return (
      <div className="page explainability-page">
        <div className="workforce-loading">
          <div className="loading-spinner" />
          <h2>Loading Explainable AI</h2>
          <p>Requesting model explanations from the backend…</p>
        </div>
      </div>
    )
  }

  if (!data && error) {
    return (
      <div className="page explainability-page">
        <div className="workforce-error" role="alert">
          <h2>Unable to load Explainable AI</h2>
          <p>{error}</p>
          <button
            type="button"
            className="primary-button"
            onClick={() => void loadExplainability()}
            disabled={loading}
          >
            {loading ? 'Retrying…' : 'Try Again'}
          </button>
        </div>
      </div>
    )
  }

  if (!data) {
    return (
      <div className="page explainability-page">
        <h1>Explainable AI</h1>
        <p>No explanation response is available.</p>
      </div>
    )
  }

  const synthetic = isSyntheticSource(data.data_source)
  const hasImportance = importanceData.length > 0
  const hasExplanations = data.forecast_explanations.length > 0

  return (
    <div className="page explainability-page">
      <div className="page-header workforce-header">
        <div>
          <span className="eyebrow">INTELLIGENCE MODULE</span>
          <h1>Explainable AI</h1>
          <p>
            Inspect global feature importance and individual contributions
            returned by the model-explanation service.
          </p>
        </div>

        <button
          type="button"
          className="primary-button"
          onClick={() => void loadExplainability()}
          disabled={loading}
        >
          {loading ? 'Refreshing…' : '↻ Refresh Analysis'}
        </button>
      </div>

      {loading && data && (
        <p role="status">Refreshing explanation data…</p>
      )}

      {error && data && (
        <div className="workforce-error" role="alert">
          <strong>Refresh failed.</strong> {error}
          <p>Showing the last successfully loaded explanation.</p>
        </div>
      )}

      <div className="workforce-source">
        <div className="source-icon">✦</div>
        <div>
          <strong>Explanation Data Source</strong>
          <span>{data.data_source || 'Source not reported by the API'}</span>
        </div>
      </div>

      {synthetic && (
        <div className="workforce-error" role="note">
          <strong>Synthetic development data</strong>
          <p>
            The source is identified as synthetic. Feature explanations from
            synthetic data do not establish how real hospital demand behaves.
            Verify the data source and model validation before operational use.
          </p>
        </div>
      )}

      <div className="explainability-info-grid">
        <div className="explainability-info-card">
          <span>MODEL</span>
          <strong>{data.summary.model || 'Not reported'}</strong>
        </div>

        <div className="explainability-info-card">
          <span>TARGET</span>
          <strong>{data.summary.target || 'Not reported'}</strong>
        </div>

        <div className="explainability-info-card">
          <span>EXPLANATION METHOD</span>
          <strong>{data.summary.explanation_method || 'Not reported'}</strong>
        </div>
      </div>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">GLOBAL INTERPRETABILITY</span>
            <h2>Global Feature Importance</h2>
            <p>
              Feature-importance values returned by the explanation service.
              These are global values, not the contribution for one selected
              forecast date.
            </p>
          </div>
        </div>

        {hasImportance ? (
          <div className="explainability-chart">
            <ResponsiveContainer width="100%" height={320}>
              <BarChart
                layout="vertical"
                data={importanceData}
                margin={{ top: 5, right: 25, left: 20, bottom: 5 }}
              >
                <CartesianGrid
                  strokeDasharray="3 3"
                  horizontal={false}
                />
                <XAxis type="number" />
                <YAxis
                  type="category"
                  dataKey="feature"
                  width={140}
                  tick={{ fontSize: 11 }}
                />
                <Tooltip
                  formatter={(value) => [
                    formatNumber(Number(value)),
                    'Returned importance value',
                  ]}
                />
                <Bar
                  dataKey="importance"
                  name="Importance"
                  fill="#6366f1"
                  radius={[0, 5, 5, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </div>
        ) : (
          <EmptyState message="No global feature-importance values were returned." />
        )}
      </section>

      <section className="workforce-card">
        <div className="workforce-card-header">
          <div>
            <span className="section-label">INDIVIDUAL PREDICTION</span>
            <h2>Why did the model make this prediction?</h2>
            <p>
              Choose a forecast date to inspect the individual contributions
              returned by the backend.
            </p>
          </div>
        </div>

        {!hasExplanations ? (
          <EmptyState message="No individual forecast explanations were returned. Global feature importance cannot replace an individual explanation." />
        ) : (
          <>
            <div className="forecast-date-selector">
              {data.forecast_explanations.map((forecast, index) => (
                <button
                  type="button"
                  key={`${forecast.date}-${index}`}
                  className={
                    index === selectedIndex
                      ? 'forecast-date active'
                      : 'forecast-date'
                  }
                  aria-pressed={index === selectedIndex}
                  onClick={() => setSelectedIndex(index)}
                >
                  {formatDate(forecast.date, {
                    day: '2-digit',
                    month: 'short',
                  })}
                </button>
              ))}
            </div>

            {selectedForecast && (
              <>
                <div className="prediction-summary">
                  <div>
                    <span>SELECTED DATE</span>
                    <strong>
                      {formatDate(selectedForecast.date, {
                        day: 'numeric',
                        month: 'long',
                        year: 'numeric',
                      })}
                    </strong>
                  </div>

                  <div>
                    <span>BASE VALUE</span>
                    <strong>{formatNumber(selectedForecast.base_value)}</strong>
                  </div>

                  <div className="prediction-highlight">
                    <span>PREDICTED PATIENT DEMAND</span>
                    <strong>{formatNumber(selectedForecast.prediction)}</strong>
                  </div>
                </div>

                <div className="factor-grid">
                  <div>
                    <h3>Feature Contributions</h3>
                    <p className="factor-description">
                      The sign of the returned SHAP value indicates whether
                      the feature moves the model output upward or downward,
                      relative to the explainer's baseline.
                    </p>

                    {factorData.length === 0 ? (
                      <EmptyState message="No feature contributions were returned for this prediction." />
                    ) : (
                      <div className="factor-list">
                        {factorData.map((factor, index) => (
                          <div
                            className="factor-row"
                            key={`${factor.feature}-${index}`}
                          >
                            <div className="factor-main">
                              <div className="factor-name">
                                {factor.feature}
                              </div>
                              <div className="factor-value">
                                Feature value: {formatNumber(factor.featureValue)}
                              </div>
                            </div>

                            <div
                              className={
                                factor.shap >= 0
                                  ? 'factor-impact positive'
                                  : 'factor-impact negative'
                              }
                            >
                              <strong>
                                {factor.shap > 0 ? '+' : ''}
                                {formatNumber(factor.shap)}
                              </strong>
                              <span>{factor.impact || 'Impact not described'}</span>
                            </div>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  <div>
                    <h3>SHAP Contributions</h3>
                    <p className="factor-description">
                      Contributions returned for the selected prediction.
                      Positive and negative values are displayed on opposite
                      sides of zero.
                    </p>

                    {factorData.length > 0 ? (
                      <div className="explainability-chart">
                        <ResponsiveContainer width="100%" height={320}>
                          <BarChart
                            layout="vertical"
                            data={factorData}
                            margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
                          >
                            <CartesianGrid
                              strokeDasharray="3 3"
                              horizontal={false}
                            />
                            <XAxis type="number" />
                            <YAxis
                              type="category"
                              dataKey="feature"
                              width={125}
                              tick={{ fontSize: 11 }}
                            />
                            <ReferenceLine x={0} stroke="#64748b" />
                            <Tooltip
                              formatter={(value) => [
                                formatNumber(Number(value)),
                                'SHAP contribution',
                              ]}
                            />
                            <Bar dataKey="shap" name="SHAP contribution">
                              {factorData.map((factor, index) => (
                                <Cell
                                  key={`${factor.feature}-${index}`}
                                  fill={factor.shap >= 0 ? '#059669' : '#dc2626'}
                                />
                              ))}
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    ) : (
                      <EmptyState message="No SHAP values are available to chart." />
                    )}
                  </div>
                </div>

                <p className="forecast-source">
                  <strong>Interpretation note:</strong> the base value and
                  contributions should be interpreted using the reported
                  explanation method and model output scale. This screen
                  displays the values supplied by the API; it does not
                  independently recompute SHAP values or certify the model.
                </p>
              </>
            )}
          </>
        )}
      </section>
    </div>
  )
}
