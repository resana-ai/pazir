"use client";

import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { ConfirmDialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { OtpInput } from "@resana/ui/otp-input";
import { toast } from "@resana/ui/toast";
import { CheckCircle2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import { useRouter } from "@/i18n/navigation";
import type { ActionResult } from "@/lib/action-result";

/**
 * Signing on the phone: the text must be scrolled to its end (the API records `viewed_to_end`),
 * a one-time code goes to the mobile HR registered, and the signature covers the exact SHA-256.
 */
export function ContractSigner({
  html,
  canSign,
  askCode: requestCode,
  sign: signWith,
  requestChange,
}: {
  html: string;
  canSign: boolean;
  /** A one-time code for this contract's exact text; the page binds the contract and its hash. */
  askCode: () => Promise<ActionResult>;
  sign: (challengeId: string, code: string) => Promise<ActionResult>;
  requestChange: (message: string) => Promise<ActionResult>;
}) {
  const t = useTranslations("contract");
  const common = useTranslations("common");
  const router = useRouter();
  const end = useRef<HTMLDivElement>(null);
  const [reached, setReached] = useState(false);
  const [challenge, setChallenge] = useState<{ id: string; destination: string } | null>(null);
  const [code, setCode] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [change, setChange] = useState("");
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();

  useEffect(() => {
    const target = end.current;
    if (!target || typeof IntersectionObserver === "undefined") return;
    const observer = new IntersectionObserver((entries) => {
      if (entries.some((entry) => entry.isIntersecting)) setReached(true);
    });
    observer.observe(target);
    return () => observer.disconnect();
  }, []);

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
      router.push("/");
    });

  return (
    <div className="grid gap-4">
      <article
        tabIndex={0}
        aria-label={t("title")}
        className="max-h-[60dvh] overflow-y-auto rounded-card border border-line bg-surface p-4 text-sm leading-7"
        onScroll={(event) => {
          const box = event.currentTarget;
          if (box.scrollTop + box.clientHeight >= box.scrollHeight - 8) setReached(true);
        }}
      >
        {/* rendered by the API from an approved template; variables are escaped there */}
        <div dangerouslySetInnerHTML={{ __html: html }} />
        <div ref={end} aria-hidden className="h-px" />
      </article>
      {problem ? (
        <Alert tone="danger" role="alert">
          {problem}
        </Alert>
      ) : null}
      {canSign ? (
        <>
          <p className="flex items-center gap-2 text-sm text-muted" aria-live="polite">
            {reached ? <CheckCircle2 aria-hidden className="size-4 text-success-fg" /> : null}
            {reached ? t("reachedEnd") : t("read")}
          </p>
          {challenge ? (
            <div className="grid gap-3">
              <p className="text-sm text-muted">{t("codeSent", { destination: challenge.destination })}</p>
              <OtpInput id="otp" label={t("code")} value={code} onChange={setCode} />
              <Button block onClick={sign} loading={pending} disabled={code.length !== 6}>
                {t("sign")}
              </Button>
            </div>
          ) : (
            <Button block onClick={askCode} loading={pending} disabled={!reached}>
              {t("getCode")}
            </Button>
          )}
          <ConfirmDialog
            open={open}
            onOpenChange={setOpen}
            trigger={
              <Button variant="outline" block>
                {t("requestChange")}
              </Button>
            }
            title={t("requestChangeTitle")}
            confirmLabel={common("continue")}
            cancelLabel={common("back")}
            loading={pending}
            confirmDisabled={change.trim().length < 5}
            onConfirm={() =>
              start(async () => {
                const result = await requestChange(change.trim());
                if (result.ok) {
                  toast({ title: t("requestSent"), tone: "success" });
                  setOpen(false);
                } else setProblem(result.message ?? common("unknownError"));
              })
            }
          >
            <Field label={t("requestChangeTitle")}>
              <Textarea rows={3} value={change} onChange={(event) => setChange(event.target.value)} />
            </Field>
          </ConfirmDialog>
        </>
      ) : null}
    </div>
  );
}
