"use client";

import { Button } from "@resana/ui/button";
import { Checkbox, CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Eye, Send } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Refine } from "@/components/refine";
import { useRouter } from "@/i18n/navigation";
import type { PreviewSelection } from "@/lib/bulk";
import type { ActionResult } from "@/lib/action-result";
import { DateInput } from "@/components/date-input";
import { ConfirmButton } from "./action-button";
import { Day } from "./day";
import { type FormAction, FormError, useActionForm } from "./form-kit";

const MAX_BATCH = 1000;

export interface Sendable {
  id: string;
  name: string;
  kind: string;
  startDate: string | null;
  /** Why the contract cannot go in a batch yet (its PDF is still being made…); null when ready. */
  blocked: string | null;
}

/**
 * Choose approved contracts to send together (line staff starting on the same day), then preview
 * the full list with every check before anything is sent.
 */
export function BulkPicker({
  preview,
  contracts,
  restored,
}: {
  preview: FormAction;
  contracts: Sendable[];
  restored?: PreviewSelection;
}) {
  const t = useTranslations("bulk");
  const kinds = useTranslations("status.employment");
  const router = useRouter();
  const fa = useLocale() === "fa";
  const [filter, setFilter] = useState("");
  const query = filter.trim().toLowerCase();
  const [picked, setPicked] = useState<Set<string>>(() => new Set(restored?.ids ?? []));
  const [onlySelected, setOnlySelected] = useState(false);
  // Re-check availability on every refresh. A blocked or removed contract cannot be submitted.
  const selected = new Set(contracts.filter((c) => !c.blocked && picked.has(c.id)).map((c) => c.id));
  const eligible = contracts.filter((c) => !c.blocked);
  const blocked = contracts.length - eligible.length;
  const visible = contracts.filter(
    (c) =>
      (!onlySelected || selected.has(c.id)) &&
      (!query || c.name.toLowerCase().includes(query) || c.id.toLowerCase().includes(query)),
  );
  const ready = visible.filter((c) => !c.blocked).map((c) => c.id);
  const shown = ready.filter((id) => selected.has(id)).length;
  const all = ready.length > 0 && shown === ready.length;
  const tooMany = selected.size + ready.length - shown > MAX_BATCH;
  const toggle = (ids: string[], on: boolean) => {
    const next = new Set(selected);
    for (const id of ids) {
      if (on) next.add(id);
      else next.delete(id);
    }
    if (next.size <= MAX_BATCH) setPicked(next);
  };
  const [channels, setChannels] = useState({
    sms: restored?.channels.includes("sms") ?? true,
    email: restored?.channels.includes("email") ?? true,
  });
  const { state, submit, pending, error } = useActionForm(preview, t("previewed"), (result: ActionResult) => {
    if (typeof result.data?.id === "string") router.push(`/bulk/${result.data.id}`);
  });
  return (
    <form action={submit} className="grid gap-6">
      <FormError state={state} />
      {[...selected].map((id) => (
        <input key={id} type="hidden" name="contract_ids" value={id} />
      ))}
      {(["sms", "email"] as const).map((channel) =>
        channels[channel] ? <input key={channel} type="hidden" name="channels" value={channel} /> : null,
      )}
      <div className="grid gap-2">
        <Input
          type="search"
          aria-label={fa ? "جستجوی قراردادها" : "Search contracts"}
          placeholder={fa ? "نام همکار یا شناسهٔ قرارداد" : "Employee name or contract ID"}
          value={filter}
          onChange={(event) => setFilter(event.target.value)}
        />
        <p role="status" className="text-sm text-muted">
          {t("selectionSummary", {
            selected: selected.size,
            hidden: selected.size - shown,
            blocked,
            visible: visible.length,
          })}
          {tooMany ? " " + t("limit") : null}
        </p>
        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            aria-pressed={onlySelected}
            disabled={!selected.size && !onlySelected}
            onClick={() => {
              setFilter("");
              setOnlySelected(!onlySelected);
            }}
          >
            {onlySelected ? t("showAll") : t("showSelected")}
          </Button>
          <Button
            type="button"
            variant="outline"
            disabled={!selected.size}
            onClick={() => {
              setPicked(new Set());
              setOnlySelected(false);
            }}
          >
            {t("clearSelection")}
          </Button>
        </div>
      </div>
      <Table>
        <THead>
          <TR>
            <TH className="w-12">
              <Checkbox
                aria-label={query ? (fa ? "انتخاب نتایج آماده" : "Select ready results") : t("selectAll")}
                checked={all ? true : shown ? "indeterminate" : false}
                disabled={ready.length === 0 || tooMany}
                onCheckedChange={(value) => toggle(ready, value === true)}
              />
            </TH>
            <TH>{t("name")}</TH>
            <TH>{t("kind")}</TH>
            <TH>{t("startDate")}</TH>
            <TH>{t("check")}</TH>
          </TR>
        </THead>
        <TBody>
          {visible.map((contract) => (
            <TR key={contract.id} data-state={selected.has(contract.id) ? "selected" : undefined}>
              <TD>
                <Checkbox
                  aria-label={contract.name}
                  checked={selected.has(contract.id)}
                  disabled={Boolean(contract.blocked) || (!selected.has(contract.id) && selected.size >= MAX_BATCH)}
                  onCheckedChange={(value) => toggle([contract.id], value === true)}
                />
              </TD>
              <TD className="font-medium">{contract.name}</TD>
              <TD>{kinds.has(contract.kind) ? kinds(contract.kind) : contract.kind}</TD>
              <TD>
                <Day value={contract.startDate} />
              </TD>
              <TD className="text-sm">
                {contract.blocked ? (
                  <span className="text-warning-fg">{contract.blocked}</span>
                ) : (
                  <span className="text-success-fg">{t("readyToSend")}</span>
                )}
              </TD>
            </TR>
          ))}
        </TBody>
      </Table>
      <fieldset className="grid gap-4 rounded-card border border-line p-4 sm:grid-cols-2">
        <legend className="px-1 text-sm font-medium">{t("options")}</legend>
        <div className="grid content-start gap-3">
          <p className="text-sm font-medium">{t("channels")}</p>
          <CheckboxField
            label={t("sms")}
            checked={channels.sms}
            onCheckedChange={(value) => setChannels((c) => ({ ...c, sms: value === true }))}
          />
          <CheckboxField
            label={t("email")}
            checked={channels.email}
            onCheckedChange={(value) => setChannels((c) => ({ ...c, email: value === true }))}
          />
        </div>
        <div className="grid content-start gap-4">
          <Field label={t("deadline")} hint={t("deadlineHint")} error={error("signing_deadline")} optional>
            <DateInput name="signing_deadline" defaultValue={restored?.deadline} />
          </Field>
          <Field label={t("message")} error={error("message")} optional>
            <Textarea name="message" defaultValue={restored?.message} rows={2} maxLength={300} />
          </Field>
          <Refine
            surface="signing_message"
            field="Note sent with a contract to sign, at most 300 characters"
            actions={["clearer", "shorten", "friendly", "fix"]}
            target="message"
          />
        </div>
      </fieldset>
      <div className="flex flex-wrap items-center justify-end gap-3">
        <p className="text-sm text-muted">{t("previewNote")}</p>
        <Button type="submit" loading={pending} disabled={selected.size === 0 || !(channels.sms || channels.email)}>
          <Eye aria-hidden /> {t("preview", { count: selected.size })}
        </Button>
      </div>
    </form>
  );
}

/**
 * HR's one explicit confirmation of exactly the list on the screen: the page binds the batch and
 * the SHA-256 of that list into `confirm`.
 */
export function ConfirmBulk({ confirm, count }: { confirm: () => Promise<ActionResult>; count: number }) {
  const t = useTranslations("bulk");
  return (
    <ConfirmButton
      action={confirm}
      label={t("send", { count })}
      title={t("sendTitle", { count })}
      description={t("sendBody")}
      success={t("queued")}
      icon={<Send aria-hidden />}
      variant="product"
    />
  );
}
