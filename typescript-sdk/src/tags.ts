export const KnownTag = {
  USE_CASE: "use_case",
  TENANT: "tenant",
  TRACE_ID: "trace_id",
  EXPERIMENT: "experiment"
} as const;

export type KnownTag = (typeof KnownTag)[keyof typeof KnownTag];

/** Return a new tag object with one key/value added or replaced. */
export function withTag(
  tags: Record<string, unknown> | undefined,
  tag: KnownTag | string,
  value: unknown
): Record<string, unknown> {
  return {
    ...(tags ?? {}),
    [tag]: value
  };
}
