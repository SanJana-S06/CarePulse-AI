import React, { useEffect, useRef } from 'react';
import Plotly from 'plotly.js-dist-min';

export default function PlotlyChart({ data, layout = {}, config = {}, style = {} }) {
  const containerRef = useRef(null);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return undefined;

    const mergedLayout = {
      font: { family: 'Inter, system-ui, sans-serif', color: '#1e293b', size: 12 },
      paper_bgcolor: 'rgba(0,0,0,0)',
      plot_bgcolor: 'rgba(0,0,0,0)',
      margin: { t: 28, r: 20, b: 44, l: 52 },
      autosize: true,
      ...layout,
    };

    const mergedConfig = {
      responsive: true,
      displayModeBar: false,
      ...config,
    };

    Plotly.react(el, data, mergedLayout, mergedConfig);

    const handleResize = () => {
      if (el) Plotly.Plots.resize(el);
    };
    window.addEventListener('resize', handleResize);
    return () => {
      window.removeEventListener('resize', handleResize);
    };
  }, [data, layout, config]);

  return <div ref={containerRef} style={{ width: '100%', height: '320px', ...style }} />;
}
