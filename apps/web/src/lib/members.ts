/** A colleague as the API lists them for pickers: a name, never an email or a phone. */
export interface Member {
  user_id: string;
  name: string;
  role: string;
  department?: string | null;
  title?: string | null;
}

export interface MemberOption {
  value: string;
  label: string;
}

/** The name behind a user id; the id itself when the person is no longer in the organisation. */
export function memberName(members: readonly Member[], userId: string | null | undefined): string | null {
  if (!userId) return null;
  return members.find((member) => member.user_id === userId)?.name ?? userId;
}

/**
 * One option per colleague. A job title or a department follows the name, so two people with the
 * same name can be told apart.
 */
export function memberOptions(members: readonly Member[]): MemberOption[] {
  return members.map((member) => {
    const detail = member.title || member.department;
    return { value: member.user_id, label: detail ? `${member.name} · ${detail}` : member.name };
  });
}
