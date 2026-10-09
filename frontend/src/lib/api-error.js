export function apiErrorMessage(json, status) {
  if (Array.isArray(json.details)) return json.details.map(item => item.message || item.msg || 'Invalid input').join('; ');
  const detail = json.detail || json.error?.message || json.error || json.message;
  if (Array.isArray(detail)) return detail.map(item => item.msg || item.message || 'Invalid input').join('; ');
  return typeof detail === 'string' && detail ? detail : `API error ${status}`;
}
