import { Alert } from "@resana/ui/alert";
import { getLocale, getTranslations } from "next-intl/server";
import { ProfileForm, type ProfileValues } from "@/components/step-forms";
import { saveProfile } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function ProfilePage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("profile");
  const lang = (await getLocale()) as "fa" | "en";
  const data = pageData(await (await api()).GET("/v1/portal/profile"));
  const purposes = Object.fromEntries(
    Object.entries((data.purposes ?? {}) as Record<string, { fa?: string; en?: string }>).map(([k, v]) => [
      k,
      (lang === "en" ? v.en : v.fa) ?? "",
    ]),
  );
  const corrections = (data.corrections_requested ?? []) as { fields?: string[]; message?: string }[];
  return (
    <div className="grid gap-4">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      {corrections.length ? (
        <Alert tone="warning">
          {t("corrections", { fields: corrections.flatMap((c) => c.fields ?? []).join("، ") })}
          {corrections.at(-1)?.message ? <span className="mt-1 block">{corrections.at(-1)?.message}</span> : null}
        </Alert>
      ) : null}
      <ProfileForm action={saveProfile} values={(data.fields ?? {}) as ProfileValues} purposes={purposes} />
    </div>
  );
}
