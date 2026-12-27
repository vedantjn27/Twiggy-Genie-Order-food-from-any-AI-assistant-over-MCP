export function destination(value: unknown): string {
  if (
    typeof value === "string" &&
    /^\/(?:oauth\/)?consent\?request_id=[a-f0-9]{32}$/.test(value)
  )
    return value;
  return typeof value === "string" &&
    /^\/(?:genie|explore(?:\/R[0-9]{3})?|cart|assistants|approvals|groups(?:\/[a-f0-9]{32})?|orders(?:\/[a-f0-9]{32})?|preferences|profile)?(?:\?[^#]*)?$/.test(
      value,
    )
    ? value
    : "/";
}
