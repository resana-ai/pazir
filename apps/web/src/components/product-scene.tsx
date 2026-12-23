"use client";

import { ArrowLeft, ArrowUpRight, Maximize2, Pin, Sparkles, X } from "lucide-react";
import { type Device, deviceScene } from "@resana/ui/iso/devices";
import { IsoPicture } from "@resana/ui/iso/picture";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import { reviewHref } from "@/lib/copilot-link";

const illustrate = (...devices: [Device, Device, Device]) =>
  deviceScene(devices.map((device, index) => ({ id: String(index), device })));
const pictures = {
  landing: illustrate("contract", "identity", "workflow"),
  desk: illustrate("compare", "people", "calendar"),
  collection: illustrate("contract", "cardfile", "approval"),
  reference: illustrate("journal", "identity", "board"),
};

export function useScene() {
  const [preview, setPreview] = useState<number | null>(null);
  const [pinned, setPinned] = useState<number | null>(null);
  const active = preview ?? pinned;
  const toggle = (index: number) => {
    setPinned(pinned === index ? null : index);
    setPreview(null);
  };
  const bindings = (index: number) => ({
    "aria-pressed": pinned === index,
    "data-selected": active === index,
    onClick: () => toggle(index),
    onPointerEnter: () => setPreview(index),
    onPointerLeave: () => setPreview(null),
    onFocus: () => setPreview(index),
    onBlur: () => setPreview(null),
    onKeyDown: (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setPreview(null);
        setPinned(null);
      }
    },
  });
  return { active, pinned, bindings, show: setPreview, toggle };
}

export function ProductScene({
  scene,
  controller,
  view,
}: {
  view?: keyof typeof pictures;
  scene?: ReturnType<typeof useScene>;
  controller?: ReturnType<typeof useScene>;
}): React.JSX.Element {
  const section = view ?? (scene ? "landing" : controller ? "collection" : "desk");
  const localScene = useScene();
  const dialog = useRef<HTMLDialogElement>(null);
  const [expanded, setExpanded] = useState(false);
  const { active, pinned, bindings, show, toggle } = scene ?? controller ?? localScene;
  const fa = useLocale() === "fa";
  const t = useTranslations("home.workflow");
  const labels =
    section === "collection"
      ? chapters.map((step) => (fa ? step[2] : step[1]))
      : [t("step0.label"), t("step1.label"), t("step2.label")];
  const parts = section === "collection" ? labels : [t("part0"), t("part1"), t("part2")];
  const at = (id: string | null) => (id !== null && /^[0-2]$/.test(id) ? Number(id) : null);
  return (
    <div className="product-scene">
      <IsoPicture
        scene={pictures[section]}
        active={active === null ? null : String(active)}
        onHover={(id) => show(at(id))}
        onPress={(id) => {
          const step = at(id);
          if (step !== null) toggle(step);
        }}
      >
        {labels.map((label, index) => (
          <button
            type="button"
            key={label}
            data-pin={index}
            data-near={active === index || undefined}
            className={scene ? "iso-tag" : "iso-pin"}
            aria-label={scene ? undefined : label}
            {...bindings(index)}
          >
            {scene ? parts[index] : (index + 1).toLocaleString(fa ? "fa-IR" : "en")}
            {scene && pinned === index ? <Pin aria-hidden /> : null}
          </button>
        ))}
      </IsoPicture>
      {!scene && (
        <>
          <button
            type="button"
            className="scene-expand"
            aria-label={t("expandScene")}
            aria-haspopup="dialog"
            title={t("expandScene")}
            onClick={() => {
              setExpanded(true);
              dialog.current?.showModal();
            }}
          >
            <Maximize2 size={17} aria-hidden />
          </button>
          <dialog ref={dialog} className="scene-viewer" aria-label={t("topic")} onClose={() => setExpanded(false)}>
            <header>
              <h2>{t("topic")}</h2>
              <button type="button" aria-label={t("closeScene")} onClick={() => dialog.current?.close()}>
                <X size={19} aria-hidden />
              </button>
            </header>
            {expanded && <ProductScene view={section} scene={controller ?? localScene} />}
            <footer aria-live="polite">
              <strong>{active === null ? t("guide") : labels[active]}</strong>
              <p>
                {active === null
                  ? t("description")
                  : section === "collection"
                    ? chapters[active]?.[fa ? 4 : 3]
                    : [t("step0.description"), t("step1.description"), t("step2.description")][active]}
              </p>
            </footer>
          </dialog>
        </>
      )}
      {active !== null && (
        <span className="scene-caption" aria-hidden>
          {pinned === active && <Pin size={14} />}
          {labels[active]}
        </span>
      )}
    </div>
  );
}

// The page header stays server-renderable. A pin keeps the chosen guide available
// while the pointer moves from the illustration to the link.
const chapters = [
  [
    "contract-review",
    "Contracts",
    "قرارداد",
    "Open a hire’s record and check the current contract and signature status.",
    "پروندهٔ نیرو را باز کنید و آخرین نسخهٔ قرارداد و وضعیت امضا را ببینید.",
  ],
  [
    "hire-intake",
    "Intake",
    "ورود نیرو",
    "Confirm the incoming hire and review their start date before the invitation.",
    "مشخصات نیروی ورودی و تاریخ شروع را پیش از دعوت بازبینی کنید.",
  ],
  [
    "task-follow-up",
    "Tasks",
    "کارها",
    "Check who owns each task and review overdue work before the first day.",
    "پیش از روز اول، مسئول هر کار و کارهای عقب‌افتاده را بررسی کنید.",
  ],
] as const;

/** Navigation only. Core requires a separate review before an AI workflow can run. */
export function CollectionReview({
  endpoint,
  org,
  locale,
}: {
  endpoint: string | null;
  org?: string | null;
  locale: string;
}) {
  const base = reviewHref(endpoint, org, locale, "first_week");
  if (!base) return null;
  const href = new URL(base);
  href.searchParams.set("guidance", "risks");
  const fa = locale === "fa";
  const hint = fa
    ? "برای بررسی ریسک‌های هفتهٔ اول، شناسهٔ نیرو را در هسته وارد کنید. لینک حاوی اطلاعات فردی نیست."
    : "Enter a hire ID in Core to review first-week risks. No personal details are sent with this link.";
  return (
    <a className="collection-review" href={href.toString()} target="_blank" rel="noopener noreferrer" title={hint}>
      <Sparkles size={16} aria-hidden />
      {fa ? "دستیار هفتهٔ اول" : "Copilot · Check week one"}
      <ArrowUpRight size={14} aria-hidden />
      <span className="sr-only">{hint}</span>
    </a>
  );
}

export function CollectionIntro({ children }: { children: ReactNode }) {
  const scene = useScene();
  const fa = useLocale() === "fa";
  const step = chapters[scene.active ?? 1] ?? chapters[0];
  const labels = fa ? "راهنمای تعاملی" : "Interactive guide";
  const route = "/reference/index.html?lang=" + (fa ? "fa" : "en") + "&section=handbook&item=";
  return (
    <section className="collection-intro">
      {children}
      <div className="collection-guide">
        <div role="group" aria-label={labels}>
          {chapters.map(([id, en, ir], index) => (
            <button key={id} type="button" {...scene.bindings(index)}>
              {scene.pinned === index ? (
                <Pin size={14} aria-hidden />
              ) : (
                <span aria-hidden>{(index + 1).toLocaleString(fa ? "fa-IR" : "en")}</span>
              )}
              {fa ? ir : en}
            </button>
          ))}
        </div>
        <div className="collection-description">
          <p aria-live="polite" aria-atomic="true">
            {fa ? step[4] : step[3]}
          </p>
          {chapters.map((chapter) =>
            chapter === step ? null : (
              <p key={chapter[0]} aria-hidden="true">
                {fa ? chapter[4] : chapter[3]}
              </p>
            ),
          )}
        </div>
        <nav aria-label={fa ? "راهنمای بخش‌ها" : "Section guides"}>
          {chapters.map(([id, en, ir], index) => (
            <a
              key={id}
              href={route + id}
              onFocus={() => scene.show(index)}
              onBlur={() => scene.show(null)}
              aria-label={(fa ? "راهنمای " : "Guide to ") + (fa ? ir : en)}
            >
              {fa ? ir : en} <ArrowLeft size={14} aria-hidden className="ltr:rotate-180" />
            </a>
          ))}
        </nav>
      </div>
      <ProductScene controller={scene} />
    </section>
  );
}
