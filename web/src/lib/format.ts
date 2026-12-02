const regions = new Intl.DisplayNames(['en'], { type: 'region' });

export function countryName(code: string) {
  return /^[A-Z]{2}$/.test(code) ? regions.of(code) || code : code;
}

export function timestamp(iso: string) {
  return iso && !iso.startsWith('0001')
    ? new Date(iso).toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      })
    : 'Pending';
}
