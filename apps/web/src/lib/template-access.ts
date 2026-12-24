import { rolesOf } from "./roles";
import type { Me } from "./session";

type Writer = Pick<Me, "id" | "org_id" | "is_agent" | "relations" | "scopes">;

export function canCopyTemplate(me: Writer | null, workspace: string, user: string) {
  if (!me || !user || !workspace || me.id !== user || me.org_id !== workspace || me.is_agent) return false;
  const role = rolesOf(me.relations);
  return me.scopes.includes("pazira.templates:write") && (role.hr || role.legal);
}
