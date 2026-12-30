import { Badge } from "@resana/ui/badge";
import { formatDate } from "@resana/ui/format";
import { FileDown } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { ActionButton } from "@/components/action-kit";
import { ContractSigner } from "@/components/contract-signer";
import { contractChallenge, contractPdf, requestChange, signContract } from "@/lib/actions";
import { api } from "@/lib/api/client";
import { pageData } from "@/lib/api/page-data";
import { requireMe } from "@/lib/steps";

type Props = { params: Promise<{ locale: string }> };

export default async function ContractPage({ params }: Props) {
  const { locale } = await params;
  await requireMe(locale);
  const t = await getTranslations("contract");
  const lang = (await getLocale()) as "fa" | "en";
  const contract = pageData(await (await api()).GET("/v1/portal/contract"), "optional");
  if (!contract) return <p className="text-sm text-muted">{t("none")}</p>;
  return (
    <div className="grid gap-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h1 className="text-xl font-bold">{t("title")}</h1>
        <Badge tone={contract.status === "completed" ? "success" : "warning"}>
          {t.has(`status.${contract.status}`) ? t(`status.${contract.status}`) : contract.status}
        </Badge>
      </div>
      {contract.signing_deadline && contract.status === "sent" ? (
        <p className="text-sm text-muted">{t("deadline", { date: formatDate(contract.signing_deadline, lang) })}</p>
      ) : null}
      <ContractSigner
        html={contract.body_html ?? ""}
        canSign={contract.status === "sent" && Boolean(contract.document_sha256)}
        askCode={contractChallenge.bind(null, contract.id, contract.document_sha256 ?? "")}
        sign={signContract.bind(null, contract.id, contract.document_sha256 ?? "")}
        requestChange={requestChange.bind(null, contract.id)}
      />
      {contract.document_sha256 ? (
        <p className="text-xs text-muted">
          {t("hash")}:{" "}
          <span className="num-latin break-all" dir="ltr">
            {contract.document_sha256}
          </span>
        </p>
      ) : null}
      <ActionButton
        action={contractPdf}
        label={t("pdf")}
        success={t("pdf")}
        variant="ghost"
        icon={<FileDown aria-hidden />}
      />
    </div>
  );
}
