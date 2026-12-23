"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Checkbox } from "@resana/ui/checkbox";
import { Label } from "@resana/ui/input";
import { OtpInput } from "@resana/ui/otp-input";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import type { ActionResult } from "@/lib/action-result";

/**
 * The employer's signature: confirm the whole text was read, receive a one-time code on the
 * signatory's own mobile (step-up), then sign the exact SHA-256 shown on the page. The page binds
 * the contract and that hash into both actions.
 */
export function SignPanel({
  askCode: requestCode,
  sign: signWith,
}: {
  askCode: () => Promise<ActionResult>;
  sign: (challengeId: string, code: string) => Promise<ActionResult>;
}) {
  const t = useTranslations("signatures");
  const common = useTranslations("common");
  const router = useRouter();
  const [read, setRead] = useState(false);
  const [challenge, setChallenge] = useState<{ id: string; destination: string } | null>(null);
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [pending, start] = useTransition();

  const askCode = () =>
    start(async () => {
      const result = await requestCode();
      if (!result.ok || typeof result.data?.challenge_id !== "string") {
        setProblem(result.message ?? common("unknownError"));
        return;
      }
      setProblem(null);
      setChallenge({ id: result.data.challenge_id, destination: String(result.data.destination_masked ?? "") });
    });

  const sign = () =>
    start(async () => {
      if (!challenge) return;
      const result = await signWith(challenge.id, code);
      if (!result.ok) {
        setProblem(result.message ?? common("unknownError"));
        return;
      }
      toast({ title: t("signed"), tone: "success" });
      router.push("/signatures");
    });

  return (
    <div className="grid gap-4">
      {problem ? (
        <Alert tone="danger" role="alert">
          {problem}
        </Alert>
      ) : null}
      <div className="flex items-start gap-3">
        <Checkbox
          id="read-to-end"
          checked={read}
          disabled={pending}
          onCheckedChange={(value) => {
            setRead(value === true);
            if (value !== true) {
              setCode("");
              setChallenge(null);
              setProblem(null);
            }
          }}
        />
        <Label htmlFor="read-to-end" className="leading-6">
          {t("readToEnd")}
        </Label>
      </div>
      {challenge ? (
        <div className="grid gap-3">
          <p className="text-sm text-muted">{t("codeSent", { destination: `\u2066${challenge.destination}\u2069` })}</p>
          <OtpInput id="otp" label={t("code")} value={code} onChange={setCode} />
          <Button onClick={sign} loading={pending} disabled={code.length !== 6}>
            {t("signNow")}
          </Button>
        </div>
      ) : (
        <Button onClick={askCode} loading={pending} disabled={!read} variant="product">
          {t("getCode")}
        </Button>
      )}
    </div>
  );
}
