import { Card, CardContent, CardHeader, CardTitle } from "@resana/ui/card";
import { formatDate, type Locale } from "@resana/ui/format";
import { FileDown } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";

export interface Letter {
  id: string;
  kind: string;
  published_at?: string | null;
  body_html?: string | null;
  pdf_url?: string | null;
}

/** A letter HR issued to me (welcome, probation outcome, equipment receipt): the text and its PDF. */
export function LetterCard({ letter }: { letter: Letter }) {
  const t = useTranslations("letters");
  const lang = useLocale() as Locale;
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">
          {t.has(`kinds.${letter.kind}`) ? t(`kinds.${letter.kind}`) : letter.kind}
        </CardTitle>
        {letter.published_at ? (
          <p className="text-xs text-muted">{t("received", { date: formatDate(letter.published_at, lang, "long") })}</p>
        ) : null}
      </CardHeader>
      <CardContent className="grid gap-3">
        {letter.body_html ? (
          // rendered by the API from the active letter template; variables are escaped there
          <div
            className="rounded-card border border-line bg-surface p-4 text-sm leading-7"
            dangerouslySetInnerHTML={{ __html: letter.body_html }}
          />
        ) : null}
        {letter.pdf_url ? (
          <a
            href={letter.pdf_url}
            className="inline-flex items-center gap-1.5 self-start text-sm font-medium text-accent underline-offset-4 hover:underline"
          >
            <FileDown aria-hidden className="size-4" /> {t("download")}
          </a>
        ) : null}
      </CardContent>
    </Card>
  );
}
