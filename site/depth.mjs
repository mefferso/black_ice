export const toInches = millimeters => Number.isFinite(millimeters) ? millimeters / 25.4 : null;

export function formatInches(inches, precision = 1) {
  if (!Number.isFinite(inches)) return '—';
  const rounded = inches.toFixed(precision);
  if (inches > 0 && Number(rounded) === 0) return '<' + (10 ** -precision).toFixed(precision);
  return rounded;
}

// Axis labels use the same tenth-inch precision as the numerical display.
// Keep the plotted series unrounded; expand the scale instead of repeating
// rounded tick labels when all modeled depths are tiny.
export function waterAxisTicks(values) {
  const peak = Math.max(0, ...values.filter(Number.isFinite));
  if (peak <= 0.1) return [0, 0.1];
  const step = Math.ceil(peak * 5) / 10;
  return [0, step, 2 * step];
}
