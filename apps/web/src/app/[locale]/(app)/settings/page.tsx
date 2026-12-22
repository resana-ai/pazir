import { redirect } from "@/i18n/navigation";

type Props = { params: Promise<{ locale: string }> };

/** `/settings` opens its first area; each area has its own address. */
export default async function SettingsPage({ params }: Props) {
  const { locale } = await params;
  redirect({ href: "/settings/employer", locale });
}
