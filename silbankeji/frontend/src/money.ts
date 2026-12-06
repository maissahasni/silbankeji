export function formatMillimes(millimes: number): string {
  const negative = millimes < 0;
  const absolute = Math.abs(millimes);
  const dinars = Math.trunc(absolute / 1000);
  const mills = absolute % 1000;
  const grouped = new Intl.NumberFormat("fr-TN").format(dinars);
  return `${negative ? "-" : ""}${grouped},${String(mills).padStart(3, "0")} DT`;
}
