function loadLevel(value: number) {
  return value >= 80 ? 'high' : value >= 60 ? 'moderate' : 'normal';
}

export function LoadMeter({
  value,
  compact = false,
}: {
  value: number | undefined;
  compact?: boolean;
}) {
  const valid = typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 100;
  const number = valid ? value : 0;
  const label = valid ? value + '%' : '—';
  return (
    <div
      className={compact ? 'inline-meter' : 'dial'}
      role={valid ? 'meter' : 'img'}
      aria-label={valid ? 'Proton server load' : 'Load unavailable'}
      aria-valuemin={valid ? 0 : undefined}
      aria-valuemax={valid ? 100 : undefined}
      aria-valuenow={valid ? value : undefined}
      data-level={loadLevel(number)}
    >
      {compact ? (
        <>
          <svg viewBox="0 0 60 5" aria-hidden="true">
            <rect width="60" height="5" rx="2.5" className="rail" />
            <rect width={number * 0.6} height="5" rx="2.5" className="fill" />
          </svg>
          <span>{label}</span>
        </>
      ) : (
        <>
          <svg viewBox="0 0 146 96" aria-hidden="true">
            <path d="M 12 82 A 62 62 0 1 1 134 82" pathLength="100" className="arc rail" />
            <path
              d="M 12 82 A 62 62 0 1 1 134 82"
              pathLength="100"
              strokeDasharray={number + ' 100'}
              className="arc fill"
              visibility={number ? 'visible' : 'hidden'}
            />
          </svg>
          <div className="dial-label">
            <b>{label}</b>
            <span>Server load</span>
          </div>
        </>
      )}
    </div>
  );
}
