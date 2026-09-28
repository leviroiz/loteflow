const moneyFormatter = new Intl.NumberFormat('pt-BR', { style: 'currency', currency: 'BRL' });
const quantityFormatter = new Intl.NumberFormat('pt-BR', { maximumFractionDigits: 3 });

export const formatMoney = value => moneyFormatter.format(Number(value) || 0);
export const formatQuantity = value => quantityFormatter.format(Number(value) || 0);
export function formatDate(value) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(String(value || ''))) return '—';
  const [year, month, day] = value.split('-');
  return `${day}/${month}/${year}`;
}
export const normalizeText = value => String(value ?? '').normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLocaleLowerCase('pt-BR');
export const optionalNumber = input => input.value === '' ? null : Number(input.value);
export const initials = value => String(value || '?').trim().split(/\s+/).slice(0, 2).map(part => part[0]).join('').toUpperCase();
