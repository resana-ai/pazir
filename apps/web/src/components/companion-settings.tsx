"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonVariants } from "@resana/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@resana/ui/card";
import { Check, ExternalLink, Info, Link2, MonitorSmartphone, Plug, Puzzle, RefreshCw, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

type Device = {
  id: string;
  name: string;
  browser: string | null;
  version: string | null;
  user_name: string | null;
  last_seen_at: string | null;
  online: boolean;
};

type Devices = { items: Device[]; status: { devices: number; online: number; open_tasks: number } };
type Extension = { state: "checking" | "missing" | "ready" | "paired"; version?: string };
type Pairing = { code: string; expires_at: string };

const WAIT_MS = 1500;
const WATCH_MS = 3 * 60 * 1000;
const DOES = ["first", "second", "third"] as const;

async function core<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/companion/${path}`, {
    cache: "no-store",
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
  });
  if (res.status === 204) return undefined as T;
  const body = (await res.json().catch(() => ({}))) as { detail?: string; title?: string };
  if (!res.ok) throw new Error(body.detail ?? body.title ?? `HTTP ${res.status}`);
  return body as T;
}

function ago(iso: string, locale: string): string {
  const seconds = Math.round((new Date(iso).getTime() - Date.now()) / 1000);
  const format = new Intl.RelativeTimeFormat(locale, { numeric: "auto" });
  const steps: [Intl.RelativeTimeFormatUnit, number][] = [
    ["day", 86400],
    ["hour", 3600],
    ["minute", 60],
  ];
  for (const [unit, size] of steps) {
    if (Math.abs(seconds) >= size) return format.format(Math.round(seconds / size), unit);
  }
  return format.format(seconds, "second");
}

function useExtension(): [Extension, () => void] {
  const [found, setFound] = useState<Extension>({ state: "checking" });
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);
  const ping = useCallback(() => {
    window.postMessage({ source: "resana-web", type: "ping" }, window.location.origin);
  }, []);
  useEffect(() => {
    const listen = (event: MessageEvent) => {
      if (event.source !== window || event.origin !== window.location.origin) return;
      const data = event.data as { source?: string; type?: string; paired?: boolean; version?: string } | null;
      if (!data || data.source !== "resana-overlay" || data.type !== "hello") return;
      if (timer.current) clearTimeout(timer.current);
      setFound({ state: data.paired ? "paired" : "ready", ...(data.version ? { version: data.version } : {}) });
    };
    window.addEventListener("message", listen);
    ping();
    timer.current = setTimeout(
      () => setFound((now) => (now.state === "checking" ? { state: "missing" } : now)),
      WAIT_MS,
    );
    return () => {
      window.removeEventListener("message", listen);
      if (timer.current) clearTimeout(timer.current);
    };
  }, [ping]);
  return [found, ping];
}

export function CompanionSettings({ coreUrl, manager }: { coreUrl: string; manager: boolean }) {
  const t = useTranslations("companion");
  const locale = useLocale();
  const [extension, ping] = useExtension();
  const [pairing, setPairing] = useState<Pairing | null>(null);
  const [devices, setDevices] = useState<Devices | null>(null);
  const [failed, setFailed] = useState(false);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const known = useRef<Set<string> | null>(null);
  const waiting = useRef<Pairing | null>(null);

  const load = useCallback(async () => {
    try {
      const next = await core<Devices>("devices");
      const before = known.current;
      if (waiting.current && before && next.items.some((d) => !before.has(d.id))) {
        waiting.current = null;
        setPairing(null);
        ping();
        setNote({ tone: "success", text: t("pairedBody") });
      }
      known.current = new Set(next.items.map((d) => d.id));
      setDevices(next);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [ping, t]);

  useEffect(() => {
    const first = setTimeout(() => void load(), 0);
    const every = setInterval(() => void load(), pairing ? 2500 : 30_000);
    return () => {
      clearTimeout(first);
      clearInterval(every);
    };
  }, [load, pairing]);

  useEffect(() => {
    if (!pairing) return;
    const left = Math.max(0, Math.min(WATCH_MS, new Date(pairing.expires_at).getTime() - Date.now()));
    const stop = setTimeout(() => {
      waiting.current = null;
      setPairing(null);
    }, left);
    const again = setInterval(ping, 2500);
    return () => {
      clearTimeout(stop);
      clearInterval(again);
    };
  }, [pairing, ping]);

  async function pair() {
    setBusy(true);
    setNote(null);
    try {
      const started = await core<Pairing>("pairings", { method: "POST", body: "{}" });
      known.current = new Set((devices?.items ?? []).map((d) => d.id));
      waiting.current = started;
      setPairing(started);
      window.postMessage(
        { source: "resana-web", type: "pair", core: coreUrl, code: started.code },
        window.location.origin,
      );
    } catch (error) {
      setNote({ tone: "danger", text: `${t("pairFailed")}: ${(error as Error).message}` });
    } finally {
      setBusy(false);
    }
  }

  async function unpair(device: Device) {
    try {
      await core<void>(`devices/${device.id}`, { method: "DELETE" });
      setNote({ tone: "success", text: t("unpaired", { name: device.name }) });
      await load();
    } catch (error) {
      setNote({ tone: "danger", text: (error as Error).message });
    }
  }

  const items = devices?.items ?? [];
  const status = devices?.status;

  return (
    <div className="flex flex-col gap-5">
      <meta name="resana-companion" content="1" />
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Puzzle className="size-5 text-muted" strokeWidth={1.75} aria-hidden />
            {t("title")}
          </CardTitle>
          <CardDescription>{t("body")}</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line bg-surface-2 px-4 py-3">
            <div className="flex min-w-0 items-center gap-3">
              <MonitorSmartphone className="size-5 shrink-0 text-muted" strokeWidth={1.75} aria-hidden />
              <div className="min-w-0">
                <p className="text-sm font-semibold">{t(`extension.${extension.state}`)}</p>
                <p className="text-xs text-muted">
                  {extension.state === "missing"
                    ? t("install")
                    : extension.version
                      ? t("version", { version: extension.version })
                      : t("checking")}
                </p>
              </div>
            </div>
            {extension.state === "paired" ? (
              <Badge tone="success">
                <Check className="size-3.5" aria-hidden />
                {t("pairedHere")}
              </Badge>
            ) : (
              <Button onClick={pair} disabled={busy || extension.state === "checking" || Boolean(pairing)}>
                <Link2 aria-hidden />
                {t("pair")}
              </Button>
            )}
          </div>
          {pairing ? (
            <div role="status" className="flex flex-col gap-2 rounded-xl border border-line bg-surface px-4 py-3">
              <p className="text-sm font-semibold">{t("confirmTitle")}</p>
              <p className="text-sm text-muted">{extension.state === "missing" ? t("enterCode") : t("confirmBody")}</p>
              <p dir="ltr" className="font-mono text-2xl font-bold tracking-[0.2em] tabular-nums">
                {pairing.code}
              </p>
              <p className="text-xs text-muted">{t("expires", { when: ago(pairing.expires_at, locale) })}</p>
            </div>
          ) : null}
          {note ? (
            <p role="status" className={note.tone === "success" ? "text-sm text-success-fg" : "text-sm text-danger-fg"}>
              {note.text}
            </p>
          ) : null}
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row items-start justify-between gap-3">
          <div>
            <CardTitle icon={<MonitorSmartphone aria-hidden />}>{t("devices")}</CardTitle>
            <CardDescription>
              {status
                ? t("summary", { online: status.online, total: status.devices, tasks: status.open_tasks })
                : manager
                  ? t("devicesAll")
                  : t("devicesMine")}
            </CardDescription>
          </div>
          <Button variant="ghost" size="sm" onClick={() => void load()}>
            <RefreshCw aria-hidden />
            {t("refresh")}
          </Button>
        </CardHeader>
        <CardContent>
          {failed ? (
            <p className="text-sm text-muted">{t("unreachable")}</p>
          ) : items.length === 0 ? (
            <p className="text-sm text-muted">{devices ? t("none") : t("loading")}</p>
          ) : (
            <ul className="divide-y divide-line">
              {items.map((device) => (
                <li key={device.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                  <div className="min-w-0">
                    <p className="flex items-center gap-2 text-sm font-semibold">
                      <span className="truncate">{device.name}</span>
                      <Badge tone={device.online ? "success" : "neutral"}>
                        {device.online ? t("online") : t("offline")}
                      </Badge>
                    </p>
                    <p className="text-xs text-muted">
                      {[
                        device.browser && device.version ? `${device.browser} ${device.version}` : device.browser,
                        manager ? device.user_name : null,
                        device.last_seen_at ? t("seen", { when: ago(device.last_seen_at, locale) }) : t("neverSeen"),
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" onClick={() => void unpair(device)}>
                    <Trash2 aria-hidden />
                    {t("unpair")}
                  </Button>
                </li>
              ))}
            </ul>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle icon={<Info aria-hidden />}>{t("doesTitle")}</CardTitle>
          <CardDescription>{t("doesBody")}</CardDescription>
        </CardHeader>
        <CardContent>
          <ul className="grid gap-3 sm:grid-cols-3">
            {DOES.map((key) => (
              <li key={key} className="rounded-xl border border-line p-3 text-sm">
                <span className="block font-semibold">{t(`does.${key}.title`)}</span>
                <span className="block text-muted">{t(`does.${key}.body`)}</span>
              </li>
            ))}
          </ul>
          <p className="mt-4 text-xs text-muted">{t("privacy")}</p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Plug className="size-5 text-muted" strokeWidth={1.75} aria-hidden />
              {t("servicesTitle")}
            </CardTitle>
            <CardDescription>{t("servicesBody")}</CardDescription>
          </div>
          <a
            href={`${coreUrl}/integrations`}
            target="_blank"
            rel="noreferrer"
            className={buttonVariants({ variant: "outline", size: "sm" })}
          >
            {t("servicesManage")}
            <ExternalLink aria-hidden />
          </a>
        </CardHeader>
      </Card>
    </div>
  );
}
