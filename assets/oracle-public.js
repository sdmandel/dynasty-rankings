async function fetchOraclePublic() {
  const response = await fetch('data/oracle_public.json', { cache: 'no-cache' });
  if (!response.ok) {
    throw new Error(`HTTP ${response.status}`);
  }
  const data = await response.json();
  const teams = data.teams;
  if (!Array.isArray(teams) || teams.length !== 12
      || new Set(teams.map(t => t.team?.trim().toLowerCase())).size !== teams.length
      || new Set(teams.map(t => t.oracle_rank)).size !== teams.length
      || teams.some(t => !t.team?.trim() || !Number.isInteger(t.oracle_rank)
        || t.oracle_rank < 1 || t.oracle_rank > teams.length
        || ![t.avg_age, t.total_value, t.mlb_value, t.farm_value, t.farm_share].every(Number.isFinite)
        || t.avg_age <= 0 || t.total_value <= 0)) {
    throw new Error('Incomplete roster comparison');
  }
  return data;
}

function formatOracleDate(value) {
  if (!value) return 'Unknown';
  const date = SiteFreshness.parseTimestamp(value)?.date;
  if (!date) return String(value);
  return date.toLocaleString(undefined, {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: value.includes('T') ? 'numeric' : undefined,
    minute: value.includes('T') ? '2-digit' : undefined,
  });
}

function oracleSnapshotLabel(data) {
  const ranked = data.source_dates?.rankings;
  const archived = SiteFreshness.derive({ timestamp: data.snapshot_date }).status === 'archived';
  return [
    archived ? 'Archived snapshot' : null,
    ranked ? `Player rankings ${formatOracleDate(ranked)}` : null,
    `Standings ${formatOracleDate(data.snapshot_date)}`,
  ].filter(Boolean).join(' · ');
}

function escHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

function renderOracleFreshness(target, data, extras = []) {
  if (!target || !data) return;
  const chips = [
    `Last updated ${formatOracleDate(data.generated_at || data.generated)}`,
    data.snapshot_date ? `Snapshot ${formatOracleDate(data.snapshot_date)}` : null,
    data.week ? `Scoring period ${data.week}` : null,
    data.season_label || null,
    ...extras.filter(Boolean),
  ].filter(Boolean);

  target.innerHTML = chips.map(item => `<span class="meta-chip">${escHtml(item)}</span>`).join('');
}
