type SilbankejiMarkProps = {
  label: string;
};

export function SilbankejiMark({ label }: SilbankejiMarkProps) {
  return (
    <svg className="mark" viewBox="0 0 80 96" role="img" aria-label={label}>
      <title>{label}</title>
      <path d="M6 96c6-20 18-30 34-30s28 10 34 30" fill="var(--sb-primary)" />
      <circle cx="40" cy="58" r="18" fill="var(--sb-skin)" />
      <path d="M20 50c0-18 8-30 20-30s20 12 20 30" fill="var(--sb-accent)" />
      <ellipse cx="40" cy="50" rx="20" ry="7" fill="var(--sb-accent)" />
      <path
        d="M40 18c10 2 16 10 14 18"
        fill="none"
        stroke="var(--sb-ink)"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <circle cx="54" cy="36" r="2.4" fill="var(--sb-ink)" />
      <circle cx="33" cy="60" r="1.8" fill="var(--sb-ink)" />
      <circle cx="47" cy="60" r="1.8" fill="var(--sb-ink)" />
      <path
        d="M32 66c3 4 13 4 16 0"
        fill="none"
        stroke="var(--sb-ink)"
        strokeWidth="2"
        strokeLinecap="round"
      />
    </svg>
  );
}
