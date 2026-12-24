/**
 * What the panel shows, from the person's relations in the organisation (Core's role there and
 * Pazira's own roles): owners and admins run the organisation (as the API reads them), people
 * operations see everything, others their own queues.
 */
export function rolesOf(relations: readonly string[]) {
  const has = (relation: string) => relations.includes(relation);
  const admin = has("owner") || has("admin");
  return {
    hr: admin || has("pazira_people_ops"),
    admin,
    signatory: has("pazira_signatory"),
    legal: has("pazira_legal_reviewer"),
    reader: has("pazira_sensitive_reader"),
  };
}
