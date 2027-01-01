export const toInches = millimeters => Number.isFinite(millimeters) ? millimeters / 25.4 : null;

export function formatInches(inches, precision) {
  if (!Number.isFinite(inches)) return '—';
  const rounded = inches.toFixed(precision);
  if (inches > 0 && Number(rounded) === 0) return '<' + (10 ** -precision).toFixed(precision);
  return rounded;
}
