const options: Intl.DateTimeFormatOptions = {
  day: "numeric",
  month: "short",
  hour: "2-digit",
  minute: "2-digit",
  hourCycle: "h23",
  timeZone: "Asia/Kolkata",
};
const short = new Intl.DateTimeFormat("en-IN", options);
const full = new Intl.DateTimeFormat("en-IN", { ...options, year: "numeric" });

export function timestamp(iso: string, compact = false) {
  return (compact ? short : full).format(new Date(iso)) + " IST";
}
