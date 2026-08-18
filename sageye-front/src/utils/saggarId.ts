export function formatSaggarDate(date: Date): string {
  const pad = (value: number) => value.toString().padStart(2, '0');
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}`;
}

export function buildSaggarId(industrialPcId: string, date: Date, sequence: number): string {
  return `${industrialPcId}-${formatSaggarDate(date)}-${sequence.toString().padStart(3, '0')}`;
}
