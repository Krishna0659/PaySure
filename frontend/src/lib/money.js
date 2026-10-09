export function toPaise(value) {
  const text = String(value).trim();
  if (!/^\d+(\.\d{1,2})?$/.test(text)) throw new Error('Use a positive INR amount with at most two decimal places.');
  const [whole, fraction = ''] = text.split('.');
  const amount = Number(whole) * 100 + Number(fraction.padEnd(2, '0'));
  if (!Number.isSafeInteger(amount) || amount <= 0 || amount > 100000000) throw new Error('Amount is outside the permitted INR limit.');
  return amount;
}
export const fromPaise = value => (value / 100).toFixed(2);
export const formatPaise = value => `₹${(Number(value || 0) / 100).toLocaleString('en-IN', {minimumFractionDigits: 2, maximumFractionDigits: 2})}`;
