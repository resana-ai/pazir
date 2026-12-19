"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { OtpInput } from "@resana/ui/otp-input";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import type { ActionResult } from "@/lib/action-result";

/** "I received it": valuable items ask for a one-time code first (the page binds the item). */
export function AcknowledgeItem({
  itemId,
  acknowledge,
}: {
  itemId: string;
  acknowledge: (challengeId?: string, code?: string) => Promise<ActionResult>;
}) {
  const t = useTranslations("equipment");
  const common = useTranslations("common");
  const [challenge, setChallenge] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const run = (withCode: boolean) =>
    start(async () => {
      const result = await acknowledge(withCode ? (challenge ?? undefined) : undefined, withCode ? code : undefined);
      if (!result.ok) {
        setProblem(result.message ?? common("unknownError"));
        return;
      }
      if (result.data?.status === "code_required" && typeof result.data.challenge_id === "string") {
        setChallenge(result.data.challenge_id);
        return;
      }
      toast({ title: t("acknowledged"), tone: "success" });
    });
  return (
    <div className="grid gap-3">
      {problem ? (
        <Alert tone="danger" role="alert">
          {problem}
        </Alert>
      ) : null}
      {challenge ? (
        <>
          <p className="text-sm text-muted">{t("needsCode")}</p>
          <OtpInput id={`ack-${itemId}`} label={t("code")} value={code} onChange={setCode} />
          <Button onClick={() => run(true)} loading={pending} disabled={code.length !== 6}>
            {t("confirm")}
          </Button>
        </>
      ) : (
        <Button variant="outline" onClick={() => run(false)} loading={pending}>
          {t("acknowledge")}
        </Button>
      )}
    </div>
  );
}

/** Export or erase request; erasure keeps what the law requires and says what it kept. */
export function DataRequest({ request }: { request: (kind: "export" | "erase") => Promise<ActionResult> }) {
  const t = useTranslations("myData");
  const common = useTranslations("common");
  const [result, setResult] = useState<{ url?: string; retained?: string[]; forwarded?: boolean } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const ask = (kind: "export" | "erase") =>
    start(async () => {
      const answer = await request(kind);
      if (!answer.ok) {
        setProblem(answer.message ?? common("unknownError"));
        return;
      }
      setProblem(null);
      setResult({
        url: typeof answer.data?.url === "string" ? answer.data.url : undefined,
        retained: Array.isArray(answer.data?.retained) ? (answer.data.retained as string[]) : undefined,
        forwarded: answer.data?.status === "forwarded",
      });
    });
  return (
    <div className="grid gap-3">
      <Button variant="outline" block onClick={() => ask("export")} loading={pending}>
        {t("export")}
      </Button>
      <Button variant="danger-ghost" block onClick={() => ask("erase")} loading={pending}>
        {t("erase")}
      </Button>
      {problem ? (
        <Alert tone="danger" role="alert">
          {problem}
        </Alert>
      ) : null}
      {result?.url ? (
        <Alert tone="success" title={t("ready")}>
          <a href={result.url} className="font-medium text-accent underline">
            {t("download")}
          </a>
        </Alert>
      ) : null}
      {result?.forwarded ? <Alert tone="info">{t("forwarded")}</Alert> : null}
      {result?.retained?.length ? (
        <Alert tone="info">{t("retained", { items: result.retained.join("، ") })}</Alert>
      ) : null}
    </div>
  );
}
