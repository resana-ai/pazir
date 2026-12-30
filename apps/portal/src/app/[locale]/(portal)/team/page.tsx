import { Avatar } from "@resana/ui/avatar";
import { Card, CardContent } from "@resana/ui/card";
import { Users } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

interface Person {
  user_id: string;
  name: string;
  title?: string | null;
  intro?: string | null;
}

function PersonCard({ person, role }: { person: Person; role: string }) {
  return (
    <Card>
      <CardContent className="flex items-start gap-3 pt-6">
        <Avatar name={person.name} />
        <div className="grid gap-0.5">
          <p className="font-semibold">{person.name}</p>
          <p className="text-xs text-muted">
            {role}
            {person.title ? ` · ${person.title}` : ""}
          </p>
          {person.intro ? <p className="mt-1 text-sm leading-6">{person.intro}</p> : null}
        </div>
      </CardContent>
    </Card>
  );
}

export default async function TeamPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("team");
  const data = pageData(await (await api()).GET("/v1/portal/team"));
  const manager = data.manager as unknown as Person | null | undefined;
  const buddy = data.buddy as unknown as Person | null | undefined;
  const team = (data.team ?? []) as unknown as Person[];
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      {!manager && !buddy && team.length === 0 ? <p className="text-sm text-muted">{t("empty")}</p> : null}
      {manager ? <PersonCard person={manager} role={t("manager")} /> : null}
      {buddy ? <PersonCard person={buddy} role={t("buddy")} /> : null}
      {team.length ? (
        <h2 className="mt-2 text-sm font-semibold text-muted">
          <Users aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
          {t("teammates")}
        </h2>
      ) : null}
      {team.map((person) => (
        <PersonCard key={person.user_id} person={person} role={person.title ?? ""} />
      ))}
    </div>
  );
}
